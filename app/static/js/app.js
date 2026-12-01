if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/static/sw.js").catch(() => {});
  });
}

function updateOnlineStatus() {
  const banner = document.getElementById("offline-banner");
  if (!banner) return;
  if (navigator.onLine) {
    banner.classList.remove("visible");
  } else {
    banner.classList.add("visible");
  }
}

window.addEventListener("online", updateOnlineStatus);
window.addEventListener("offline", updateOnlineStatus);
window.addEventListener("DOMContentLoaded", updateOnlineStatus);
