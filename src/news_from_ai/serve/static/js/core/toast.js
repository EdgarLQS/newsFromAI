// Toast notification module
export function showToast(message, type = "info", duration = 4000) {
  const existing = document.querySelector(".toast");
  if (existing) existing.remove();

  const toast = document.createElement("div");
  toast.className = `toast toast-${type}`;
  toast.textContent = message;
  toast.style.cssText = `
    position: fixed; top: 20px; right: 20px; z-index: 9999;
    padding: 12px 24px; border-radius: 6px; font-size: 0.95em;
    box-shadow: 0 4px 12px rgba(0,0,0,0.15);
    animation: slideIn 0.3s ease;
    max-width: 400px;
  `;

  const colors = {
    info: "background: #dbeafe; color: #1e40af; border-left: 4px solid #3b82f6;",
    success: "background: #d1fae5; color: #065f46; border-left: 4px solid #10b981;",
    error: "background: #fee2e2; color: #991b1b; border-left: 4px solid #ef4444;",
    warning: "background: #fef3c7; color: #92400e; border-left: 4px solid #f59e0b;",
  };
  toast.style.cssText += colors[type] || colors.info;

  document.body.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = "0";
    toast.style.transition = "opacity 0.3s";
    setTimeout(() => toast.remove(), 300);
  }, duration);
}

// Add toast animation style
const style = document.createElement("style");
style.textContent = `
  @keyframes slideIn {
    from { transform: translateX(100%); opacity: 0; }
    to { transform: translateX(0); opacity: 1; }
  }
`;
document.head.appendChild(style);
