// Reactions, comments and share buttons at the foot of each Captain's Chat post.
// Share buttons always work; reactions and comments need the site's feedback service and hide themselves without it.
(function () {
  var box = document.querySelector('.feedback');
  if (!box) return;
  var api = box.getAttribute('data-api');
  var post = box.getAttribute('data-post');
  var url = box.getAttribute('data-url');
  var title = box.getAttribute('data-title');

  // Share
  var native = box.querySelector('.share-native');
  if (navigator.share && native) {
    native.hidden = false;
    native.addEventListener('click', function () { navigator.share({ title: title, url: url }).catch(function () {}); });
  }
  var copy = box.querySelector('.share-copy');
  if (copy) copy.addEventListener('click', function () {
    var done = function () { copy.textContent = 'Link copied'; setTimeout(function () { copy.textContent = 'Copy link'; }, 2000); };
    if (navigator.clipboard) navigator.clipboard.writeText(url).then(done, function () { window.prompt('Copy this link', url); });
    else window.prompt('Copy this link', url);
  });

  // Who this visitor is, so each person can react once per emoji (and tap again to undo)
  function store(key, val) {
    try { if (val === undefined) return localStorage.getItem(key); localStorage.setItem(key, val); } catch (e) { return null; }
  }
  var visitor = store('fpgc-visitor');
  if (!visitor) {
    visitor = Array.from(crypto.getRandomValues(new Uint8Array(12)), function (b) { return ('0' + b.toString(36)).slice(-2); }).join('');
    store('fpgc-visitor', visitor);
  }
  var mineKey = 'fpgc-reacted-' + post;
  var mine = {};
  try { mine = JSON.parse(store(mineKey) || '{}') || {}; } catch (e) { mine = {}; }

  var live = box.querySelectorAll('.feedback-live');
  var buttons = box.querySelectorAll('.react');
  var list = box.querySelector('.comment-list');
  var count = box.querySelector('.comment-count');
  var form = box.querySelector('.comment-form');
  var msg = box.querySelector('.comment-msg');

  function when(iso) {
    var d = new Date(iso);
    return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' });
  }

  function draw(data) {
    buttons.forEach(function (b) {
      var e = b.getAttribute('data-emoji');
      var n = (data.reactions && data.reactions[e]) || 0;
      b.querySelector('.react-n').textContent = n ? n : '';
      b.setAttribute('aria-pressed', mine[e] ? 'true' : 'false');
    });
    var cs = data.comments || [];
    count.textContent = cs.length ? '(' + cs.length + ')' : '';
    list.innerHTML = '';
    if (!cs.length) {
      var empty = document.createElement('p');
      empty.className = 'comment-empty';
      empty.textContent = 'No comments yet. Be the first!';
      list.appendChild(empty);
    }
    cs.forEach(function (c) {
      var li = document.createElement('li');
      var head = document.createElement('p');
      head.className = 'comment-head';
      var who = document.createElement('strong');
      who.textContent = c.name;
      var date = document.createElement('span');
      date.textContent = when(c.time);
      head.appendChild(who);
      head.appendChild(date);
      var body = document.createElement('p');
      body.className = 'comment-text';
      body.textContent = c.text;
      li.appendChild(head);
      li.appendChild(body);
      list.appendChild(li);
    });
  }

  function send(fields) {
    var fd = new FormData();
    fd.append('post', post);
    Object.keys(fields).forEach(function (k) { fd.append(k, fields[k]); });
    return fetch(api, { method: 'POST', body: fd }).then(function (r) {
      return r.json().then(function (j) { if (!r.ok) throw new Error(j.error || 'Something went wrong'); return j; });
    });
  }

  fetch(api + '?post=' + encodeURIComponent(post), { cache: 'no-store' })
    .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
    .then(function (data) { live.forEach(function (el) { el.hidden = false; }); draw(data); })
    .catch(function () { /* no feedback service (preview site or offline): leave just the share buttons */ });

  buttons.forEach(function (b) {
    b.addEventListener('click', function () {
      var e = b.getAttribute('data-emoji');
      b.disabled = true;
      send({ action: 'react', emoji: e, visitor: visitor }).then(function (data) {
        if (mine[e]) delete mine[e]; else mine[e] = 1;
        store(mineKey, JSON.stringify(mine));
        draw(data);
      }).catch(function () {}).then(function () { b.disabled = false; });
    });
  });

  var nameInput = form.querySelector('[name=name]');
  var saved = store('fpgc-name');
  if (saved) nameInput.value = saved;

  form.addEventListener('submit', function (ev) {
    ev.preventDefault();
    var btn = form.querySelector('button');
    var f = new FormData(form);
    btn.disabled = true;
    msg.textContent = 'Posting…';
    send({ action: 'comment', name: f.get('name'), text: f.get('text'), website: f.get('website') || '' })
      .then(function (data) {
        store('fpgc-name', f.get('name'));
        form.querySelector('[name=text]').value = '';
        msg.textContent = 'Thanks! Your comment is up.';
        draw(data);
      })
      .catch(function (err) { msg.textContent = err.message; })
      .then(function () { btn.disabled = false; });
  });
})();
