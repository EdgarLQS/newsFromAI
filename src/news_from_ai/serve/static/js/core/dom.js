// DOM helper utilities
export function $(selector, parent = document) {
  return parent.querySelector(selector);
}

export function $$(selector, parent = document) {
  return parent.querySelectorAll(selector);
}

export function el(tag, attrs = {}, children = []) {
  const element = document.createElement(tag);
  for (const [key, val] of Object.entries(attrs)) {
    if (key === "className") {
      element.className = val;
    } else if (key === "dataset") {
      Object.assign(element.dataset, val);
    } else if (key.startsWith("on")) {
      element.addEventListener(key.slice(2).toLowerCase(), val);
    } else if (key === "style" && typeof val === "object") {
      Object.assign(element.style, val);
    } else if (key === "textContent") {
      element.textContent = val;
    } else if (key === "innerHTML") {
      element.innerHTML = val;
    } else {
      element.setAttribute(key, val);
    }
  }
  if (typeof children === "string") {
    element.textContent = children;
  } else if (Array.isArray(children)) {
    children.forEach((c) => {
      if (typeof c === "string") element.appendChild(document.createTextNode(c));
      else if (c instanceof Node) element.appendChild(c);
    });
  }
  return element;
}

export function clear(parent) {
  parent.innerHTML = "";
}

export function show(element) {
  element.classList.remove("hidden");
}

export function hide(element) {
  element.classList.add("hidden");
}

export function toggle(element) {
  element.classList.toggle("hidden");
}

export function debounce(fn, delay = 300) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), delay);
  };
}
