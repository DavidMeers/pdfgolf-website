<?php
// Floresta Parque Golf Club: TEST of online score entry. Nothing here is official.
//
// GET  scores-test.php?comp=ID                 every card entered for that competition (JSON)
// GET  scores-test.php?photo=ID                the photo of a card
// POST scores-test.php action=submit           comp, name, marker, hcp, scores (JSON list of 18), photo (optional file)
// POST scores-test.php action=delete           comp, id: take one card off the leaderboard
// POST scores-test.php action=reset            clear every test card and photo
//
// Stored in api/data/scores-test.php, a file that starts with exit so it can never be read from the web.
// Photos go in api/data/scores-test-photos/, which the web can only reach through this script.

declare(strict_types=1);

const GUARD = "<?php exit; ?>\n";
const MAX_NAME = 40;
const MAX_PHOTO = 8 * 1024 * 1024;

$DATA = __DIR__ . '/data';
$PHOTOS = "$DATA/scores-test-photos";
if (!is_dir($PHOTOS)) { @mkdir($PHOTOS, 0750, true); }
$FILE = "$DATA/scores-test.php";

header('X-Robots-Tag: noindex');

function out($data, int $code = 200): void {
    http_response_code($code);
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: no-store');
    echo json_encode($data, JSON_UNESCAPED_UNICODE);
    exit;
}

function with_store(string $file, callable $fn) {
    $h = fopen($file, 'c+');
    if (!$h) { out(['error' => 'Storage unavailable'], 500); }
    flock($h, LOCK_EX);
    $raw = stream_get_contents($h);
    $data = $raw ? json_decode(substr($raw, strlen(GUARD)), true) : null;
    if (!is_array($data)) { $data = []; }
    [$data, $result] = $fn($data);
    if ($data !== null) {
        ftruncate($h, 0);
        rewind($h);
        fwrite($h, GUARD . json_encode($data, JSON_UNESCAPED_UNICODE));
        fflush($h);
    }
    flock($h, LOCK_UN);
    fclose($h);
    return $result;
}

function read_store(string $file): array {
    if (!is_file($file)) { return []; }
    $d = json_decode(substr((string)file_get_contents($file), strlen(GUARD)), true);
    return is_array($d) ? $d : [];
}

function clean_name(string $s): string {
    $s = trim(preg_replace('/\s+/u', ' ', strip_tags($s)));
    return mb_substr($s, 0, MAX_NAME);
}

function valid_comp(string $c): bool {
    return $c === 'practice' || $c === 'practice-medal' || (bool)preg_match('/^\d{4}-\d{2}-\d{2}$/', $c);
}

function cards(array $d, string $comp): array {
    return array_values($d['cards'][$comp] ?? []);
}

if ($_SERVER['REQUEST_METHOD'] === 'GET') {
    if (isset($_GET['photo'])) {
        $id = (string)$_GET['photo'];
        $path = "$PHOTOS/$id.jpg";
        if (!preg_match('/^[a-f0-9]{16}$/', $id) || !is_file($path)) { out(['error' => 'No photo'], 404); }
        header('Content-Type: image/jpeg');
        header('Cache-Control: private, max-age=3600');
        readfile($path);
        exit;
    }
    $comp = (string)($_GET['comp'] ?? '');
    if (!valid_comp($comp)) { out(['error' => 'Unknown competition'], 400); }
    out(['cards' => cards(read_store($FILE), $comp)]);
}

$action = $_POST['action'] ?? '';

if ($action === 'reset') {
    with_store($FILE, fn($d) => [[], null]);
    foreach (glob("$PHOTOS/*.jpg") ?: [] as $p) { @unlink($p); }
    out(['ok' => true]);
}

$comp = (string)($_POST['comp'] ?? '');
if (!valid_comp($comp)) { out(['error' => 'Unknown competition'], 400); }

if ($action === 'delete') {
    $id = (string)($_POST['id'] ?? '');
    $res = with_store($FILE, function ($d) use ($comp, $id, $PHOTOS) {
        if (!isset($d['cards'][$comp][$id])) { return [null, ['error' => 'That card has already gone']]; }
        $photo = $d['cards'][$comp][$id]['photo'] ?? null;
        if ($photo) { @unlink("$PHOTOS/$photo.jpg"); }
        unset($d['cards'][$comp][$id]);
        if (empty($d['cards'][$comp])) { unset($d['cards'][$comp]); }
        return [$d, ['cards' => cards($d, $comp)]];
    });
    out($res, isset($res['error']) ? 409 : 200);
}

if ($action === 'submit') {
    $name = clean_name((string)($_POST['name'] ?? ''));
    $marker = clean_name((string)($_POST['marker'] ?? ''));
    $hcp = filter_var($_POST['hcp'] ?? '', FILTER_VALIDATE_INT, ['options' => ['min_range' => -10, 'max_range' => 54]]);
    $scores = json_decode((string)($_POST['scores'] ?? ''), true);
    if (mb_strlen($name) < 2) { out(['error' => 'Please enter your name'], 400); }
    if ($hcp === false) { out(['error' => 'Please enter your playing handicap'], 400); }
    if (!is_array($scores) || count($scores) !== 18) { out(['error' => 'The card needs all 18 holes'], 400); }
    foreach ($scores as $s) {
        // 0 means the player picked up (no return on that hole)
        if (!is_int($s) || $s < 0 || $s > 15) { out(['error' => 'Each hole needs a score, or P for a pick up'], 400); }
    }

    $photo = null;
    if (!empty($_FILES['photo']) && ($_FILES['photo']['error'] ?? UPLOAD_ERR_NO_FILE) !== UPLOAD_ERR_NO_FILE) {
        $f = $_FILES['photo'];
        if ($f['error'] !== UPLOAD_ERR_OK || $f['size'] > MAX_PHOTO) { out(['error' => 'The photo could not be uploaded, please try a smaller one'], 400); }
        $info = @getimagesize($f['tmp_name']);
        if (!$info || $info[2] !== IMAGETYPE_JPEG) { out(['error' => 'The photo needs to be a JPEG picture'], 400); }
        $photo = bin2hex(random_bytes(8));
        if (!move_uploaded_file($f['tmp_name'], "$PHOTOS/$photo.jpg")) { out(['error' => 'The photo could not be saved'], 500); }
    }

    $res = with_store($FILE, function ($d) use ($comp, $name, $marker, $hcp, $scores, $photo, $PHOTOS) {
        // Entering your card again replaces the earlier one
        $id = null;
        foreach ($d['cards'][$comp] ?? [] as $k => $c) {
            if (mb_strtolower($c['name']) === mb_strtolower($name)) { $id = $k; }
        }
        $old = $id ? ($d['cards'][$comp][$id]['photo'] ?? null) : null;
        if ($old && $photo) { @unlink("$PHOTOS/$old.jpg"); }
        $id = $id ?: bin2hex(random_bytes(6));
        $d['cards'][$comp][$id] = [
            'id' => $id, 'name' => $name, 'marker' => $marker, 'hcp' => $hcp,
            'scores' => $scores, 'photo' => $photo ?: $old, 'at' => time(),
        ];
        return [$d, ['cards' => cards($d, $comp), 'id' => $id]];
    });
    out($res);
}

out(['error' => 'Unknown action'], 400);
