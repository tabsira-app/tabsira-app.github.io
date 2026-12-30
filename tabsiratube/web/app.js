(function () {
  var DATA = null, app = document.getElementById('app'), side = document.getElementById('side');
  var state = { category: 'الكل', q: '' };
  var CATS = ['الكل', 'تلاوة', 'أحاديث', 'خطب', 'قصص الأنبياء', 'أذكار', 'تفسير'];

  function esc(s) { return (s || '').replace(/[&<>"]/g, function (c) { return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]; }); }
  function thumb(id) { return 'https://i.ytimg.com/vi/' + id + '/mqdefault.jpg'; }
  function hi(id) { return 'https://i.ytimg.com/vi/' + id + '/maxresdefault.jpg'; }
  function ch(id) { for (var i = 0; i < DATA.channels.length; i++) if (DATA.channels[i].id === id) return DATA.channels[i]; return { id: id, name: '', handle: '', category: '' }; }
  function ago(iso) {
    var t = Date.parse(iso); if (!t) return '';
    var d = (Date.now() - t) / 1000;
    if (d < 3600) return 'قبل ' + Math.max(1, Math.round(d / 60)) + ' دقيقة';
    if (d < 86400) return 'قبل ' + Math.round(d / 3600) + ' ساعة';
    if (d < 2592000) return 'قبل ' + Math.round(d / 86400) + ' يوم';
    if (d < 31536000) return 'قبل ' + Math.round(d / 2592000) + ' شهر';
    return 'قبل ' + Math.round(d / 31536000) + ' سنة';
  }
  function norm(s) {
    return (s || '').toLowerCase()
      .replace(/[\u064B-\u065F\u0640]/g, '')
      .replace(/[أإآٱ]/g, 'ا').replace(/ة/g, 'ه').replace(/ى/g, 'ي').replace(/ؤ/g, 'و').replace(/ئ/g, 'ي')
      .replace(/ابن/g, 'بن')
      .split(' ').map(function (w) { return w.length > 3 && w.indexOf('ال') === 0 ? w.slice(2) : w; }).join(' ');
  }
  function store(k, v) { if (v === undefined) { try { return JSON.parse(localStorage.getItem('tt_' + k) || '[]'); } catch (e) { return []; } } localStorage.setItem('tt_' + k, JSON.stringify(v)); }
  function isSaved(id) { return store('saved').indexOf(id) >= 0; }
  function toggleSaved(id) { var s = store('saved'); var i = s.indexOf(id); if (i >= 0) s.splice(i, 1); else s.unshift(id); store('saved', s); }
  function markWatched(id) { var h = store('hist').filter(function (x) { return x !== id; }); h.unshift(id); store('hist', h.slice(0, 200)); }
  function isSub(id) { return store('subs').indexOf(id) >= 0; }
  function toggleSub(id) { var s = store('subs'); var i = s.indexOf(id); if (i >= 0) s.splice(i, 1); else s.unshift(id); store('subs', s); }

  function card(v) {
    var c = ch(v.cid);
    return '<div class="card" data-vid="' + v.id + '">' +
      '<div class="thumb"><img loading="lazy" src="' + thumb(v.id) + '" alt=""></div>' +
      '<div class="row"><div class="avatar">' + esc(c.name.slice(0, 1)) + '</div><div>' +
      '<h3>' + esc(v.title) + '</h3>' +
      '<p class="meta">' + esc(c.name) + ' · ' + ago(v.published) + '</p>' +
      '</div></div></div>';
  }

  function nav() {
    var items = [['#/home', 'الرئيسية'], ['#/shorts', 'شورتس'], ['#/subs', 'الاشتراكات'], ['#/library', 'سجل المشاهدة'], ['#/saved', 'محفوظ']];
    var h = items.map(function (it) { return '<a href="' + it[0] + '">' + it[1] + '</a>'; }).join('');
    h += '<div class="sec">الأقسام</div>';
    h += CATS.slice(1).map(function (c) { return '<a href="#/cat/' + encodeURIComponent(c) + '">' + c + '</a>'; }).join('');
    h += '<div class="sec">قنوات</div>';
    h += DATA.channels.map(function (c) { return '<a href="#/channel/' + c.id + '">' + esc(c.name.length > 22 ? c.name.slice(0, 22) + '…' : c.name) + '</a>'; }).join('');
    side.innerHTML = h;
  }

  function videosFor(cat) {
    return DATA.videos.filter(function (v) { return cat === 'الكل' || ch(v.cid).category === cat; })
      .sort(function (a, b) { return Date.parse(b.published) - Date.parse(a.published); });
  }

  function viewHome() {
    var list = videosFor(state.category);
    app.innerHTML = '<div class="chips">' + CATS.map(function (c) {
      return '<button class="chip' + (c === state.category ? ' on' : '') + '" data-cat="' + c + '">' + c + '</button>';
    }).join('') + '</div><div class="notice">الفيديوهات من قنوات موثوقة فقط. المدة وعدد المشاهدات بيظهروا لما مفتاح YouTube Data API يتضاف.</div>' +
      '<div class="grid">' + list.map(card).join('') + '</div>';
    Array.prototype.forEach.call(app.querySelectorAll('.chip'), function (b) {
      b.onclick = function () { state.category = b.getAttribute('data-cat'); viewHome(); };
    });
  }

  function viewSearch() {
    var q = norm(state.q);
    var vids = DATA.videos.filter(function (v) { return norm(v.title).indexOf(q) >= 0; });
    var chs = DATA.channels.filter(function (c) { return norm(c.name).indexOf(q) >= 0 || norm(c.handle).indexOf(q) >= 0; });
    var html = '<div class="chips"><b style="padding:6px 4px">نتائج: ' + esc(state.q) + '</b></div>';
    if (chs.length) {
      html += '<div class="grid">' + chs.map(function (c) {
        return '<div class="card" data-cid="' + c.id + '"><div class="row"><div class="avatar" style="width:44px;height:44px;font-size:18px">' + esc(c.name.slice(0, 1)) + '</div><div><h3>' + esc(c.name) + '</h3><p class="meta">' + esc(c.handle) + ' · ' + c.category + '</p></div></div></div>';
      }).join('') + '</div>';
    }
    if (vids.length) html += '<div class="grid">' + vids.map(card).join('') + '</div>';
    else if (!chs.length) html += '<div class="empty">مفيش نتائج. جرّب كلمة تانية.</div>';
    else html += '<div class="notice">مفيش فيديوهات بالكلمة دي، بس فيه قنوات مطابقة فوق.</div>';
    app.innerHTML = html;
  }

  function viewWatch(id) {
    var v = DATA.videos.filter(function (x) { return x.id === id; })[0];
    if (!v) { app.innerHTML = '<div class="empty">الفيديو مش موجود.</div>'; return; }
    markWatched(id);
    var c = ch(v.cid);
    var rel = videosFor('الكل').filter(function (x) { return x.id !== id; }).slice(0, 8);
    app.innerHTML =
      '<div class="watch"><div>' +
      '<div class="player"><iframe src="https://www.youtube.com/embed/' + id + '?rel=0" allowfullscreen allow="autoplay; encrypted-media"></iframe></div>' +
      '<h1 class="wtitle">' + esc(v.title) + '</h1>' +
      '<div class="wmeta">' + ago(v.published) + ' · ' + esc(c.name) + '</div>' +
      '<div class="acts">' +
      '<button class="act"><svg viewBox="0 0 24 24" width="17" height="17" fill="currentColor"><path d="M1 21h4V9H1v12zM23 10c0-1.1-.9-2-2-2h-6.31l.95-4.57.03-.32c0-.41-.17-.79-.44-1.06L14.17 1 7.59 7.59C7.22 7.95 7 8.45 7 9v10c0 1.1.9 2 2 2h9c.83 0 1.54-.5 1.84-1.22l3.02-7.05c.09-.23.14-.47.14-.73v-2z"/></svg> أعجبني</button><button class="act"><svg viewBox="0 0 24 24" width="17" height="17" fill="currentColor"><path d="M15 3H6c-.83 0-1.54.5-1.84 1.22L1.14 11.27c-.09.23-.14.47-.14.73v2c0 1.1.9 2 2 2h6.31l-.95 4.57-.03.32c0 .41.17.79.44 1.06L9.83 23l6.59-6.59c.36-.36.58-.86.58-1.41V5c0-1.1-.9-2-2-2zM23 3h-4v12h4V3z"/></svg> لم يعجبني</button>' +
      '<button class="act" id="shareBtn"><svg viewBox="0 0 24 24" width="17" height="17" fill="currentColor"><path d="M18 16.08c-.76 0-1.44.3-1.96.77L8.91 12.7c.05-.23.09-.46.09-.7s-.04-.47-.09-.7l7.05-4.11c.54.5 1.25.81 2.04.81 1.66 0 3-1.34 3-3s-1.34-3-3-3-3 1.34-3 3c0 .24.04.47.09.7L8.04 9.81C7.5 9.31 6.79 9 6 9c-1.66 0-3 1.34-3 3s1.34 3 3 3c.79 0 1.5-.31 2.04-.81l7.12 4.16c-.05.21-.08.43-.08.65 0 1.61 1.31 2.92 2.92 2.92s2.92-1.31 2.92-2.92-1.31-2.92-2.92-2.92z"/></svg> مشاركة</button>' +
      '<button class="act' + (isSaved(id) ? ' on' : '') + '" id="saveBtn"><svg viewBox="0 0 24 24" width="17" height="17" fill="currentColor"><path d="M17 3H7c-1.1 0-1.99.9-1.99 2L5 21l7-3 7 3V5c0-1.1-.9-2-2-2z"/></svg> ' + (isSaved(id) ? 'محفوظ' : 'حفظ') + '</button>' +
      '</div>' +
      '<div class="chrow"><div class="avatar" style="width:40px;height:40px">' + esc(c.name.slice(0, 1)) + '</div>' +
      '<div style="flex:1"><div style="font-weight:700">' + esc(c.name) + '</div><div class="cmeta">' + esc(c.handle) + '</div></div>' +
      '<button class="sub" id="subBtn">' + (isSub(c.id) ? 'مشترك' : 'اشترك') + '</button></div>' +
      (v.desc ? '<div class="desc">' + esc(v.desc) + '</div>' : '') +
      '<h4 style="margin:18px 0 8px;font-size:14px">التعليقات</h4>' +
      '<div class="cmt">قسم التعليقات جاهز لكن محتاج مفتاح YouTube Data API عشان يجيب التعليقات.</div>' +
      '</div><aside class="rel"><h4>فيديوهات مقترحة</h4>' +
      rel.map(function (r) {
        return '<div class="item" data-vid="' + r.id + '"><div class="t"><img loading="lazy" src="' + thumb(r.id) + '"></div>' +
          '<div><b>' + esc(r.title) + '</b><span>' + esc(ch(r.cid).name) + ' · ' + ago(r.published) + '</span></div></div>';
      }).join('') + '</aside></div>';
    document.getElementById('saveBtn').onclick = function () { toggleSaved(id); viewWatch(id); };
    document.getElementById('subBtn').onclick = function () { toggleSub(c.id); viewWatch(id); };
    document.getElementById('shareBtn').onclick = function () {
      var u = location.origin + location.pathname + '#/watch/' + id;
      if (navigator.share) navigator.share({ title: v.title, url: u }); else { navigator.clipboard.writeText(u); alert('اتنسخ لينك الفيديو'); }
    };
  }

  function viewChannel(cid) {
    var c = ch(cid);
    var list = DATA.videos.filter(function (v) { return v.cid === cid; }).sort(function (a, b) { return Date.parse(b.published) - Date.parse(a.published); });
    app.innerHTML = '<div class="chan"><div class="banner"></div>' +
      '<div class="chead"><div class="cav">' + esc(c.name.slice(0, 1)) + '</div>' +
      '<div style="flex:1"><div class="cname">' + esc(c.name) + '</div><div class="cmeta">' + esc(c.handle) + ' · ' + list.length + ' فيديو</div></div>' +
      '<button class="sub" id="csub">' + (isSub(cid) ? 'مشترك' : 'اشترك') + '</button></div>' +
      '<div class="tabs"><button class="tab on">فيديوهات</button><button class="tab">شورتس</button><button class="tab">حول</button></div>' +
      (list.length ? '<div class="grid" style="margin-top:18px">' + list.map(card).join('') + '</div>' : '<div class="empty">مفيش فيديوهات على القناة دي.</div>') +
      '</div>';
    document.getElementById('csub').onclick = function () { toggleSub(cid); viewChannel(cid); };
  }

  function viewList(title, ids) {
    var list = ids.map(function (id) { return DATA.videos.filter(function (v) { return v.id === id; })[0]; }).filter(Boolean);
    app.innerHTML = '<div class="chips"><b style="padding:6px 4px">' + title + ' (' + list.length + ')</b></div>' +
      (list.length ? '<div class="grid">' + list.map(card).join('') + '</div>' : '<div class="empty">مفيش حاجة هنا لسه.</div>');
  }

  function viewSubs() {
    var subs = store('subs');
    var list = DATA.channels.filter(function (c) { return subs.indexOf(c.id) >= 0; });
    app.innerHTML = '<div class="chips"><b style="padding:6px 4px">الاشتراكات</b></div>' +
      (list.length ? '<div class="grid">' + list.map(function (c) {
        return '<div class="card" data-cid="' + c.id + '"><div class="row"><div class="avatar" style="width:44px;height:44px;font-size:18px">' + esc(c.name.slice(0, 1)) + '</div><div><h3>' + esc(c.name) + '</h3><p class="meta">' + esc(c.handle) + '</p></div></div></div>';
      }).join('') + '</div>' : '<div class="empty">لسه مش مشترك في قنوات. افتح أي قناة واضغط «اشترك».</div>');
  }

  function viewShorts() {
    app.innerHTML = '<div class="chips"><b style="padding:6px 4px">شورتس</b></div><div class="notice">شورتس بتحتاج مدة الفيديو من مفتاح YouTube Data API عشان تتفلتر صح — لحد ما المفتاح يتضاف، القسم ده مش هيعرض حاجة.</div>';
  }

  function route() {
    var h = location.hash || '#/home';
    var parts = h.replace('#/', '').split('/');
    if (parts[0] === 'watch') return viewWatch(parts[1]);
    if (parts[0] === 'channel') return viewChannel(parts[1]);
    if (parts[0] === 'search') { state.q = decodeURIComponent(parts[1] || ''); document.getElementById('q').value = state.q; return viewSearch(); }
    if (parts[0] === 'cat') { state.category = decodeURIComponent(parts[1] || 'الكل'); return viewHome(); }
    if (parts[0] === 'subs') return viewSubs();
    if (parts[0] === 'library') return viewList('المكتبة', store('hist'));
    if (parts[0] === 'saved') return viewList('محفوظ', store('saved'));
    if (parts[0] === 'shorts') return viewShorts();
    return viewHome();
  }

  app.addEventListener('click', function (e) {
    var el = e.target.closest('[data-vid]');
    if (el) { location.hash = '#/watch/' + el.getAttribute('data-vid'); return; }
    var ce = e.target.closest('[data-cid]');
    if (ce) { location.hash = '#/channel/' + ce.getAttribute('data-cid'); }
  });

  document.getElementById('searchForm').addEventListener('submit', function (e) {
    e.preventDefault();
    var q = document.getElementById('q').value.trim();
    if (q) location.hash = '#/search/' + encodeURIComponent(q);
  });

  document.getElementById('themeBtn').onclick = function () {
    var cur = document.documentElement.getAttribute('data-theme');
    var next = cur === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    localStorage.setItem('tt_theme', next);
  };

  fetch('data.json').then(function (r) { return r.json(); }).then(function (d) {
    DATA = d;
    var saved = localStorage.getItem('tt_theme');
    if (saved) document.documentElement.setAttribute('data-theme', saved);
    else if (window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches) document.documentElement.setAttribute('data-theme', 'light');
    nav();
    route();
    window.addEventListener('hashchange', route);
  }).catch(function (e) {
    app.innerHTML = '<div class="empty">مقدرتش أحمّل بيانات الفيديوهات (data.json).</div>';
  });
})();
