<?php
// Floresta Parque Golf Club: TEST of online score entry. Nothing here is official.
//
// GET  scores-test.php?comp=ID                 every card entered for that competition (JSON)
// GET  scores-test.php?photo=ID                the photo of a card
// POST scores-test.php action=submit           comp, name, marker, hcp, scores (JSON list of 18), photo (optional file)
// POST scores-test.php action=delete           comp, id: take one card off the leaderboard
// POST scores-test.php action=reset            clear every test card and photo
// POST scores-test.php action=read             photo: read the players and scores off a photo of the card
//                                              (needs api/data/ai-key.php, written at deploy from the ANTHROPIC_API_KEY secret)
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
    if (isset($_GET['readlog'])) { out(read_store("$DATA/scores-test-readlog.php")); }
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

// Sonnet reads handwriting far better than Haiku (Haiku got about 30 of 72 holes wrong on a test card); about 2 US cents a card
const AI_MODEL = 'claude-sonnet-5-5';
const READS_PER_DAY = 150;

const READ_PROMPT = <<<TXT
This is a photo of a golf scorecard from Golf Santo Antonio (Floresta Parque Golf Club) in Portugal, filled in by hand.
Up to four players, A to D, are written at the top, each with a handicap index (like 12.5) and a Strokes Received figure (a whole number).
In the 18 hole rows, columns A, B, C and D hold each player's result for that hole. It is usually written as the gross score followed
by the Stableford points, so "52" means 5 strokes and 2 points, and "34" means 3 strokes and 4 points. A dash on its own means the player
picked up: record gross as null and picked_up as true. A number followed by a dash means that score earned 0 points.
The OUT, IN and TOTAL rows near the bottom hold each player's points totals.
The INDICATE TEE USED boxes show which tees were played: a tick against the first row means white tees, otherwise the ticked or
filled colour (yellow or red). Record it as "white", "yellow" or "red", or null if unclear.
Read every player and every hole carefully, holes 1 to 18 in order. Use null for anything you cannot read with confidence; never guess.
Leave out player rows that are empty.
TXT;

function read_schema(): array {
    $n = fn($t) => ['type' => [$t, 'null']];
    return [
        'type' => 'object',
        'properties' => [
            'competition' => $n('string'),
            'tees' => $n('string'),
            'players' => ['type' => 'array', 'items' => [
                'type' => 'object',
                'properties' => [
                    'letter' => ['type' => 'string'],
                    'name' => ['type' => 'string'],
                    'handicap_index' => $n('number'),
                    'strokes_received' => $n('integer'),
                    'holes' => ['type' => 'array', 'minItems' => 18, 'maxItems' => 18, 'items' => [
                        'type' => 'object',
                        'properties' => ['gross' => $n('integer'), 'picked_up' => ['type' => 'boolean'], 'points' => $n('integer')],
                        'required' => ['gross', 'picked_up', 'points'],
                    ]],
                    'total_points' => $n('integer'),
                ],
                'required' => ['letter', 'name', 'strokes_received', 'holes'],
            ]],
        ],
        'required' => ['players'],
    ];
}

function log_read(string $DATA, array $entry): void {
    with_store("$DATA/scores-test-readlog.php", function ($d) use ($entry) {
        $d[] = ['at' => date('c'), 'model' => AI_MODEL] + $entry;
        return [array_slice($d, -5), null];
    });
}

function read_card(string $key, string $jpeg, string $DATA): array {
    $t0 = microtime(true);
    $body = json_encode([
        'model' => AI_MODEL,
        'max_tokens' => 6000,
        'tools' => [['name' => 'record_scorecard', 'description' => 'Record what is written on the scorecard.', 'input_schema' => read_schema()]],
        // Newer models don't accept a forced tool, so ask for it in the prompt and let the model call it
        'tool_choice' => ['type' => 'auto'],
        'messages' => [['role' => 'user', 'content' => [
            ['type' => 'image', 'source' => ['type' => 'base64', 'media_type' => 'image/jpeg', 'data' => base64_encode($jpeg)]],
            ['type' => 'text', 'text' => READ_PROMPT . "\nRecord everything by calling the record_scorecard tool once."],
        ]]],
    ]);
    $headers = ['content-type: application/json', 'anthropic-version: 2023-06-01', "x-api-key: $key"];
    $ch = curl_init('https://api.anthropic.com/v1/messages');
    curl_setopt_array($ch, [CURLOPT_POST => true, CURLOPT_POSTFIELDS => $body, CURLOPT_HTTPHEADER => $headers,
        CURLOPT_RETURNTRANSFER => true, CURLOPT_CONNECTTIMEOUT => 15, CURLOPT_TIMEOUT => 120]);
    $raw = curl_exec($ch);
    $code = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $cerr = curl_error($ch);
    curl_close($ch);
    $res = json_decode((string)$raw, true);
    $secs = round(microtime(true) - $t0, 1);
    if ($code !== 200 || !is_array($res)) {
        log_read($DATA, ['error' => "HTTP $code $cerr", 'secs' => $secs, 'detail' => substr((string)$raw, 0, 400)]);
        out(['error' => 'The card could not be read just now. Please type your scores in instead.'], 502);
    }
    foreach ($res['content'] ?? [] as $block) {
        if (($block['type'] ?? '') === 'tool_use') {
            log_read($DATA, ['secs' => $secs, 'usage' => $res['usage'] ?? null, 'card' => $block['input']]);
            return $block['input'];
        }
    }
    log_read($DATA, ['error' => 'No tool_use block', 'secs' => $secs, 'stop' => $res['stop_reason'] ?? null, 'usage' => $res['usage'] ?? null]);
    out(['error' => 'The card could not be read. Please try a clearer photo, or type your scores in.'], 502);
}

if ($action === 'read') {
    $keyFile = "$DATA/ai-key.php";
    $key = is_file($keyFile) ? (string)(include $keyFile) : '';
    if ($key === '') { out(['code' => 'not_enabled', 'error' => 'Automatic card reading is not switched on yet'], 503); }
    $f = $_FILES['photo'] ?? null;
    if (!$f || $f['error'] !== UPLOAD_ERR_OK || $f['size'] > MAX_PHOTO) { out(['error' => 'The photo could not be uploaded, please try a smaller one'], 400); }
    $info = @getimagesize($f['tmp_name']);
    if (!$info || $info[2] !== IMAGETYPE_JPEG) { out(['error' => 'The photo needs to be a JPEG picture'], 400); }
    // Daily cap so the reading service can never run up a big bill
    $today = date('Y-m-d');
    $ok = with_store("$DATA/scores-test-reads.php", function ($d) use ($today) {
        if (($d['day'] ?? '') !== $today) { $d = ['day' => $today, 'n' => 0]; }
        if ($d['n'] >= READS_PER_DAY) { return [null, false]; }
        $d['n']++;
        return [$d, true];
    });
    if (!$ok) { out(['error' => 'The card reader has done its limit for today. Please type your scores in.'], 429); }
    // Reading a card can take longer than PHP's usual 30 second limit
    @set_time_limit(150);
    @ignore_user_abort(true);
    // TEST ONLY: read_card keeps the last few readings (and failures) so they can be checked against the cards
    out(['card' => read_card($key, (string)file_get_contents($f['tmp_name']), $DATA)]);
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
