(function () {
  var konfig = JSON.parse(document.getElementById('konfig').textContent);
  var rp = function (n) { return 'Rp' + Math.round(n).toLocaleString('id-ID'); };
  var kursi = Array.prototype.slice.call(document.querySelectorAll('input[name=kursi]'));
  var tombol = document.getElementById('tombol-pesan');
  var daftar = document.getElementById('daftar-kursi');

  function dipilih() { return kursi.filter(function (k) { return k.checked; }); }
  function setTeks(id, v) { var el = document.getElementById(id); if (el) el.textContent = v; }

  function hitung() {
    var pilih = dipilih();
    var tiket = pilih.reduce(function (s, k) { return s + (konfig.harga[k.dataset.zona] || 0); }, 0);
    var makanan = 0;
    Object.keys(konfig.menu).forEach(function (id) {
      var el = document.getElementById('qty_' + id);
      if (el) makanan += (parseInt(el.value, 10) || 0) * konfig.menu[id].harga;
    });
    var subtotal = tiket + makanan;
    var diskon = Math.floor(subtotal * konfig.diskon / 100);
    setTeks('jml-kursi', pilih.length);
    setTeks('t-tiket', rp(tiket));
    setTeks('t-makanan', rp(makanan));
    setTeks('t-subtotal', rp(subtotal));
    setTeks('t-diskon', '-' + rp(diskon));
    setTeks('t-total', rp(subtotal - diskon));
    daftar.innerHTML = '';
    if (!pilih.length) {
      var kosong = document.createElement('li');
      kosong.className = 'lembut'; kosong.style.cssText = 'background:none;padding:0;font-weight:400';
      kosong.textContent = 'Belum ada kursi dipilih.';
      daftar.appendChild(kosong);
    }
    pilih.forEach(function (k) {
      var li = document.createElement('li');
      li.textContent = k.value;
      daftar.appendChild(li);
    });
    if (tombol) tombol.disabled = pilih.length === 0;
  }

  kursi.forEach(function (k) {
    k.addEventListener('change', function () {
      if (dipilih().length > konfig.maks) {
        k.checked = false;
        alert('Maksimal ' + konfig.maks + ' kursi per pesanan.');
      }
      hitung();
    });
  });
  document.querySelectorAll('.stepper button').forEach(function (b) {
    b.addEventListener('click', function () {
      var el = document.getElementById('qty_' + b.dataset.menu);
      var maks = parseInt(el.max, 10) || 10;
      el.value = Math.min(maks, Math.max(0, (parseInt(el.value, 10) || 0) + parseInt(b.dataset.delta, 10)));
      hitung();
    });
  });
  document.querySelectorAll('.stepper input').forEach(function (el) { el.addEventListener('input', hitung); });
  hitung();
})();
