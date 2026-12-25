self.addEventListener('push', (event) => {
  const { title, body, url, image, tag } = event.data.json();
  event.waitUntil(
    self.registration.showNotification(title, {
      body,
      image, 
      tag, 
      renotify: Boolean(tag), 
      icon: '/avatar.png',
      data: { url }, 
    }),
  );
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  event.waitUntil(self.clients.openWindow(event.notification.data?.url ?? '/'));
});