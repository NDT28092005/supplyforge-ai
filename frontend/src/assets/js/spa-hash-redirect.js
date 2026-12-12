(function () {
  var path = window.location.pathname;
  if (path && path !== '/' && !path.endsWith('.html') && !path.endsWith('.js') && !path.endsWith('.css') && !window.location.hash) {
    var search = window.location.search || '';
    window.location.replace('/#' + path + search);
  }
})();
