<?php
// Floresta Parque Golf Club: DEMO of online tee time booking. Nothing here is official.
//
// GET  booking-demo.php                       all bookings (JSON)
// POST booking-demo.php action=book           comp, time, name: put a name in a four ball
// POST booking-demo.php action=cancel         comp, time, name: take a name out
// POST booking-demo.php action=reset          back to the names copied from the clubhouse board
//
// The first time it runs, it loads the board names from booking-demo-seed.php.
//
// Stored in api/data/booking-demo.php, a file that starts with exit so it can never be read from the web.

declare(strict_types=1);

const GUARD = "<?php exit; ?>\n";
const MAX_NAME = 40;
const PER_GROUP = 4;

$DATA = __DIR__ . '/data';
if (!is_dir($DATA)) { @mkdir($DATA, 0750, true); }
$FILE = "$DATA/booking-demo.php";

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

function view(array $d): array {
    return ['bookings' => (object)($d['bookings'] ?? []), 'updated' => (object)($d['updated'] ?? [])];
}

function clean_name(string $s): string {
    $s = trim(preg_replace('/\s+/u', ' ', strip_tags($s)));
    return mb_substr($s, 0, MAX_NAME);
}

function valid_time(string $t): bool {
    if (!preg_match('/^(\d{2}):(\d{2})$/', $t, $m)) { return false; }
    $mins = (int)$m[1] * 60 + (int)$m[2];
    return $mins >= 7 * 60 && $mins <= 17 * 60 && $mins % 10 === 0;
}

// Add the names from the board photos to whatever is already there (skipping anyone already down)
function seeded(array $d): array {
    $seed = is_file(__DIR__ . '/booking-demo-seed.php') ? (include __DIR__ . '/booking-demo-seed.php') : [];
    foreach ((array)$seed as $comp => $groups) {
        foreach ($groups as $time => $names) {
            foreach ($names as $name) {
                $taken = false;
                foreach ($d['bookings'][$comp] ?? [] as $g) {
                    foreach ($g as $n) { if (mb_strtolower($n) === mb_strtolower($name)) { $taken = true; } }
                }
                if ($taken || count($d['bookings'][$comp][$time] ?? []) >= PER_GROUP) { continue; }
                $d['bookings'][$comp][$time][] = $name;
            }
            if (isset($d["bookings"][$comp])) { ksort($d["bookings"][$comp]); }
        }
        $d['updated'][$comp] = time();
    }
    $d['seeded'] = true;
    return $d;
}

if ($_SERVER['REQUEST_METHOD'] === 'GET') {
    $d = read_store($FILE);
    if (empty($d['seeded'])) {
        $d = with_store($FILE, function ($d) { if (empty($d['seeded'])) { $d = seeded($d); return [$d, $d]; } return [null, $d]; });
    }
    out(view($d));
}

$action = $_POST['action'] ?? '';

if ($action === 'reset') {
    out(with_store($FILE, function ($d) { $d = seeded([]); return [$d, view($d)]; }));
}

$comp = (string)($_POST['comp'] ?? '');
$time = (string)($_POST['time'] ?? '');
$name = clean_name((string)($_POST['name'] ?? ''));

if (!preg_match('/^\d{4}-\d{2}-\d{2}$/', $comp)) { out(['error' => 'Unknown competition'], 400); }
if (!valid_time($time)) { out(['error' => 'Unknown tee time'], 400); }
if (mb_strlen($name) < 2) { out(['error' => 'Please enter a name'], 400); }

if ($action === 'book') {
    $res = with_store($FILE, function ($d) use ($comp, $time, $name) {
        $sheet = $d['bookings'][$comp] ?? [];
        foreach ($sheet as $t => $names) {
            foreach ($names as $n) {
                if (mb_strtolower($n) === mb_strtolower($name)) {
                    return [null, ['error' => "$name is already down for $t"]];
                }
            }
        }
        $group = $sheet[$time] ?? [];
        if (count($group) >= PER_GROUP) { return [null, ['error' => "The $time four ball is full"]]; }
        $group[] = $name;
        $sheet[$time] = $group;
        ksort($sheet);
        $d['bookings'][$comp] = $sheet;
        $d['updated'][$comp] = time();
        return [$d, view($d)];
    });
    out($res, isset($res['error']) ? 409 : 200);
}

if ($action === 'cancel') {
    $res = with_store($FILE, function ($d) use ($comp, $time, $name) {
        $group = $d['bookings'][$comp][$time] ?? [];
        $left = array_values(array_filter($group, fn($n) => mb_strtolower($n) !== mb_strtolower($name)));
        if (count($left) === count($group)) { return [null, ['error' => "$name is not in the $time group"]]; }
        if ($left) { $d['bookings'][$comp][$time] = $left; } else { unset($d['bookings'][$comp][$time]); }
        if (empty($d['bookings'][$comp])) { unset($d['bookings'][$comp]); }
        $d['updated'][$comp] = time();
        return [$d, view($d)];
    });
    out($res, isset($res['error']) ? 409 : 200);
}

out(['error' => 'Unknown action'], 400);
