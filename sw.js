var C="ai-pulse-v2",A=["./","./index.html","./manifest.json","./icon.svg"];
self.addEventListener("install",function(e){e.waitUntil(caches.open(C).then(function(c){return c.addAll(A)}).then(function(){return self.skipWaiting()}))});
self.addEventListener("activate",function(e){e.waitUntil(caches.keys().then(function(k){return Promise.all(k.filter(function(x){return x!==C}).map(function(x){return caches.delete(x)}))}).then(function(){return self.clients.claim()}))});
self.addEventListener("fetch",function(e){
  var r=e.request;
  if(r.method!=="GET")return;
  var u=new URL(r.url);
  if(u.origin!==location.origin)return;
  if(u.pathname.slice(-9)==="data.json"){
    e.respondWith(fetch(r,{cache:"no-store"}).then(function(n){if(n.ok){var k=n.clone();caches.open(C).then(function(x){x.put(r,k)})}return n}).catch(function(){return caches.match(r).then(function(c){return c||caches.match("./data.json")})}));
    return;
  }
  e.respondWith(caches.match(r).then(function(c){return c||fetch(r).then(function(n){if(n.ok){var k=n.clone();caches.open(C).then(function(x){x.put(r,k)})}return n}).catch(function(){return r.mode==="navigate"?caches.match("./index.html"):null})}));
});
