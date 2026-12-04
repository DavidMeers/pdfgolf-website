<?php
// Floresta Parque Golf Club: reactions and comments on Captain's Chat posts.
//
// GET  feedback.php?post=SLUG                 reactions and comments for a post (JSON)
// POST feedback.php action=react              toggle one emoji reaction for this visitor
// POST feedback.php action=comment            add a comment (shows straight away)
// GET  feedback.php?action=delete&...         confirm page for removing a comment (link from the email)
// POST feedback.php action=delete&...         removes the comment
//
// Everything is stored in api/data/ as .php files that start with exit, so they can never be read
// from the web even if .htaccess is ignored. The deploy never uploads into data/, so nothing is lost on publish.

declare(strict_types=1);

const NOTIFY_TO = 'pdfgolfclubpdf@outlook.com';   // who gets the email with the Delete link
const NOTIFY_FROM = 'noreply@pdfgolf.com';
const SITE = 'https://pdfgolf.com/';
const EMOJIS = ['👏', '❤️', '😂', '⛳', '🍷'];
const MAX_NAME = 40;
const MAX_TEXT = 1000;
const GUARD = "<?php exit; ?>\n";

$DATA = __DIR__ . '/data';
if (!is_dir($DATA)) { @mkdir($DATA, 0750, true); }

function out($data, int $code = 200): void {
    http_response_code($code);
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: no-store');
    echo json_encode($data, JSON_UNESCAPED_UNICODE);
    exit;
}

function page(string $title, string $body): void {
    header('Content-Type: text/html; charset=utf-8');
    header('Cache-Control: no-store');
    header('X-Robots-Tag: noindex');
    echo '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
       . '<meta name="robots" content="noindex"><title>' . htmlspecialchars($title) . '</title>'
       . '<body style="font-family:system-ui,sans-serif;max-width:36rem;margin:2rem auto;padding:0 1rem;color:#1F2D45">'
       . $body . '</body>';
    exit;
}

function secret(string $dir): string {
    $f = "$dir/secret.php";
    if (!is_file($f)) {
        file_put_contents($f, GUARD . bin2hex(random_bytes(32)), LOCK_EX);
        @chmod($f, 0640);
    }
    return trim(substr((string)file_get_contents($f), strlen(GUARD)));
}

function valid_post(string $slug): bool {
    return (bool)preg_match('/^[a-z0-9][a-z0-9-]{0,99}$/', $slug)
        && is_file(dirname(__DIR__) . "/news/$slug/index.html");
}

// Read-modify-write one JSON store under an exclusive lock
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
    $raw = (string)file_get_contents($file);
    $d = json_decode(substr($raw, strlen(GUARD)), true);
    return is_array($d) ? $d : [];
}

function public_view(array $d): array {
    $r = [];
    foreach (EMOJIS as $e) { $r[$e] = count($d['reactions'][$e] ?? []); }
    $c = array_map(fn($x) => ['id' => $x['id'], 'name' => $x['name'], 'text' => $x['text'], 'time' => $x['time']],
                   $d['comments'] ?? []);
    return ['reactions' => $r, 'comments' => $c];
}

function sign(string $secret, string $post, string $id): string {
    return hash_hmac('sha256', "$post|$id", $secret);
}

// Simple per-visitor limits for comments: one every 30 seconds, 10 a day
function rate_ok(string $dir, string $secret): bool {
    $ip = hash_hmac('sha256', $_SERVER['REMOTE_ADDR'] ?? '', $secret);
    return with_store("$dir/rate.php", function ($d) use ($ip) {
        $now = time();
        foreach ($d as $k => $times) {
            $d[$k] = array_values(array_filter($times, fn($t) => $t > $now - 86400));
            if (!$d[$k]) { unset($d[$k]); }
        }
        $mine = $d[$ip] ?? [];
        if (count($mine) >= 10 || ($mine && max($mine) > $now - 30)) { return [$d, false]; }
        $mine[] = $now;
        $d[$ip] = $mine;
        return [$d, true];
    });
}

$secret = secret($DATA);
$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
$action = $_POST['action'] ?? $_GET['action'] ?? 'get';
$post = (string)($_POST['post'] ?? $_GET['post'] ?? '');

if (!valid_post($post)) {
    if ($action === 'delete') { page('Not found', '<p>That post could not be found.</p>'); }
    out(['error' => 'Unknown post'], 404);
}
$file = "$DATA/post-$post.php";

// Delete flow: the email link opens a confirm page (so email link scanners can't delete anything), the button posts back
if ($action === 'delete') {
    $id = (string)($_POST['id'] ?? $_GET['id'] ?? '');
    $sig = (string)($_POST['sig'] ?? $_GET['sig'] ?? '');
    if (!preg_match('/^[a-f0-9]{16}$/', $id) || !hash_equals(sign($secret, $post, $id), $sig)) {
        page('Link not valid', '<p>Sorry, that delete link is not valid.</p>');
    }
    $found = null;
    foreach (read_store($file)['comments'] ?? [] as $c) { if ($c['id'] === $id) { $found = $c; } }
    $back = '<p><a href="' . SITE . 'news/' . htmlspecialchars($post) . '/">Back to the post</a></p>';
    if (!$found) { page('Already removed', '<h1>Already removed</h1><p>That comment is no longer on the post.</p>' . $back); }
    if ($method !== 'POST') {
        page('Remove this comment?',
            '<h1>Remove this comment?</h1><p><strong>' . htmlspecialchars($found['name']) . '</strong> wrote:</p>'
            . '<blockquote style="border-left:4px solid #2D6E73;margin:0 0 1.5rem;padding:0.25rem 1rem;white-space:pre-wrap">'
            . htmlspecialchars($found['text']) . '</blockquote>'
            . '<form method="post"><input type="hidden" name="action" value="delete">'
            . '<input type="hidden" name="post" value="' . htmlspecialchars($post) . '">'
            . '<input type="hidden" name="id" value="' . $id . '"><input type="hidden" name="sig" value="' . $sig . '">'
            . '<button style="font:inherit;font-weight:600;background:#1F2D45;color:#fff;border:0;border-radius:4px;padding:0.7rem 1.3rem;cursor:pointer">Remove comment</button>'
            . '</form>' . $back);
    }
    with_store($file, function ($d) use ($id) {
        $d['comments'] = array_values(array_filter($d['comments'] ?? [], fn($c) => $c['id'] !== $id));
        return [$d, true];
    });
    page('Comment removed', '<h1>Comment removed</h1><p>It no longer shows on the post.</p>' . $back);
}

if ($method === 'GET') {
    out(public_view(read_store($file)));
}

if ($method !== 'POST') { out(['error' => 'Method not allowed'], 405); }

if ($action === 'react') {
    $emoji = (string)($_POST['emoji'] ?? '');
    $visitor = (string)($_POST['visitor'] ?? '');
    if (!in_array($emoji, EMOJIS, true) || !preg_match('/^[a-z0-9]{16,40}$/', $visitor)) {
        out(['error' => 'Bad reaction'], 400);
    }
    $who = substr(hash_hmac('sha256', $visitor, $secret), 0, 20);
    $result = with_store($file, function ($d) use ($emoji, $who) {
        $list = $d['reactions'][$emoji] ?? [];
        $i = array_search($who, $list, true);
        if ($i === false) { $list[] = $who; } else { array_splice($list, $i, 1); }
        $d['reactions'][$emoji] = $list;
        return [$d, public_view($d)];
    });
    out($result);
}

if ($action === 'comment') {
    if (($_POST['website'] ?? '') !== '') { out(['ok' => true]); }   // honeypot: bots fill in every box
    $name = trim(preg_replace('/\s+/u', ' ', (string)($_POST['name'] ?? '')));
    $text = trim(str_replace("\r\n", "\n", (string)($_POST['text'] ?? '')));
    $text = preg_replace("/\n{3,}/", "\n\n", $text);
    if ($name === '' || $text === '') { out(['error' => 'Please add your name and a comment.'], 400); }
    if (mb_strlen($name) > MAX_NAME || mb_strlen($text) > MAX_TEXT) { out(['error' => 'That is a bit long, please shorten it.'], 400); }
    if (preg_match_all('#https?://#i', $text) > 2) { out(['error' => 'Please include no more than two links.'], 400); }
    if (!rate_ok($DATA, $secret)) { out(['error' => 'Thanks! Please wait a moment before posting again.'], 429); }

    $comment = ['id' => bin2hex(random_bytes(8)), 'name' => $name, 'text' => $text, 'time' => gmdate('c')];
    $result = with_store($file, function ($d) use ($comment) {
        $d['comments'][] = $comment;
        return [$d, public_view($d)];
    });

    $link = SITE . 'api/feedback.php?action=delete&post=' . rawurlencode($post) . '&id=' . $comment['id']
          . '&sig=' . sign($secret, $post, $comment['id']);
    $subject = '=?UTF-8?B?' . base64_encode("New comment from $name on the website") . '?=';
    $body = "$name commented on " . SITE . "news/$post/\n\n$text\n\n"
          . "It is already showing on the post. If it needs to come down, open this link and press Remove comment:\n$link\n";
    @mail(NOTIFY_TO, $subject, $body,
          "From: Floresta Parque website <" . NOTIFY_FROM . ">\r\nContent-Type: text/plain; charset=utf-8\r\n");

    out($result);
}

out(['error' => 'Unknown action'], 400);
