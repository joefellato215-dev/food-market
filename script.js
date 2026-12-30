const menuToggle = document.querySelector(".menu-toggle");
const navLinks = document.querySelector("#nav-links");

menuToggle?.addEventListener("click", () => {
  const open = navLinks.classList.toggle("open");
  menuToggle.setAttribute("aria-expanded", open);
  menuToggle.textContent = open ? "×" : "☰";
});

document.querySelectorAll(".nav-links a").forEach(link => {
  link.addEventListener("click", () => {
    navLinks.classList.remove("open");
    menuToggle?.setAttribute("aria-expanded", "false");
    if (menuToggle) menuToggle.textContent = "☰";
  });
});

// Phase 1 motion foundation: reveal elements only when they enter the viewport.
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

if (reduceMotion) {
  document.querySelectorAll(".reveal").forEach(el => el.classList.add("visible"));
} else {
  const observer = new IntersectionObserver((entries) => {
    entries.forEach(entry => {
      if (!entry.isIntersecting) return;
      entry.target.classList.add("visible");
      observer.unobserve(entry.target);
    });
  }, {
    threshold: 0.12,
    rootMargin: "0px 0px -6% 0px"
  });

  document.querySelectorAll(".reveal").forEach(el => observer.observe(el));
}

// Lightweight hero parallax. Disabled on small screens and reduced-motion devices.
const heroFood = document.querySelector(".main-food");
let ticking = false;

function updateParallax() {
  if (!heroFood || reduceMotion || window.innerWidth < 700) {
    ticking = false;
    return;
  }

  const y = Math.min(window.scrollY * -0.045, 34);
  heroFood.style.transform = `translate3d(0, ${y}px, 0)`;
  ticking = false;
}

window.addEventListener("scroll", () => {
  if (!ticking) {
    window.requestAnimationFrame(updateParallax);
    ticking = true;
  }
}, { passive: true });

// Order inquiry form. Sends validated requests to the Food Market API.
const orderForm = document.querySelector("#order-form");
const formNote = document.querySelector("#form-note");

const bindProductLinks = () => {
  document.querySelectorAll(".product-card .text-link[data-product]").forEach((link) => {
    link.addEventListener("click", () => {
      const productField = orderForm?.querySelector('[name="product"]');
      const product = link.dataset.product;

      if (productField && product) {
        productField.value = product;
      }
    });
  });
};

bindProductLinks();

const loadMenuFromAPI = async () => {
  const productGrid = document.querySelector(".product-grid");

  if (!productGrid) return;

  try {
    const response = await fetch("/api/products", {
      method: "GET",
      headers: {
        "Accept": "application/json"
      }
    });

    if (!response.ok) {
      throw new Error("Menu API unavailable.");
    }

    const result = await response.json();

    if (!result.success || !Array.isArray(result.products) || !result.products.length) {
      throw new Error("Menu API returned no products.");
    }

    const escapeHTML = (value) => {
      return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
    };

    const formatPrice = (value) => {
      const price = Number(value);

      if (!Number.isFinite(price) || price <= 0) {
        return "Ask for a quote";
      }

      return `From ₱${price.toLocaleString("en-PH")}`;
    };

    const cards = result.products.map((product, index) => {
      const name = escapeHTML(product.name || "Food Item");
      const description = escapeHTML(
        product.description || "Prepared with care for your table."
      );
      const category = escapeHTML(product.category || "MENU");
      const productImages = Array.isArray(product.images) && product.images.length
        ? product.images
        : [product.image || "assets/images/products/whole-lechon.webp"];

      const imageList = productImages
        .slice(0, 8)
        .map((value) => String(value || "").trim())
        .filter(Boolean);

      if (!imageList.length) {
        imageList.push("assets/images/products/whole-lechon.webp");
      }

      const image = escapeHTML(imageList[0]);

      const fulfillment = escapeHTML(
        product.fulfillment || "Pickup / Delivery"
      );
      const availableQuantity = Number(product.available_quantity);

      const availability = Number.isFinite(availableQuantity) && availableQuantity >= 0
        ? `${availableQuantity} available`
        : fulfillment;

      const productName = escapeHTML(product.name || "Food Item");
      const sellerNameDisplay = escapeHTML(product.seller_name || "Seller");
      const sellerLocationDisplay = escapeHTML(product.location || "");

      const galleryImages = imageList.map((imageSrc, imageIndex) => `
        <button
          type="button"
          class="product-gallery-thumb${imageIndex === 0 ? " is-active" : ""}"
          data-gallery-image="${escapeHTML(imageSrc)}"
          aria-label="View ${name} photo ${imageIndex + 1}"
        >
          <img
            src="${escapeHTML(imageSrc)}"
            alt="${name} photo ${imageIndex + 1}"
            loading="lazy"
            decoding="async"
          >
        </button>
      `).join("");

      return `
        <article class="product-card reveal visible">
          <div class="food-placeholder product-food p${(index % 4) + 1}">
            <img
              class="product-main-image"
              src="${image}"
              alt="${name}"
              loading="lazy"
              decoding="async"
            >
          </div>
          ${imageList.length > 1 ? `
            <div class="product-gallery" aria-label="${name} photos">
              ${galleryImages}
            </div>
          ` : ""}
          <div class="product-info">
            <span class="tag">${category}</span>
            <h3>${name}</h3>
            <p>${description}</p>
            <div class="product-seller">
              <strong>${sellerNameDisplay}</strong>
              ${sellerLocationDisplay ? `<span>${sellerLocationDisplay}</span>` : ""}
            </div>
            <div class="product-meta">
              <strong>${formatPrice(product.price)}</strong>
              <span>${availability}</span>
            </div>
            <div class="product-order-actions">
              <a
                href="#order"
                class="text-link"
                data-product="${productName}"
              >Order Form ↗</a>
              <button
                type="button"
                class="text-link product-direct-order"
                data-product="${productName}"
                data-price="${escapeHTML(product.price)}"
                data-seller-name="${escapeHTML(product.seller_name || "")}"
                data-seller-phone="${escapeHTML(product.seller_phone || "")}"
                data-seller-email="${escapeHTML(product.seller_email || "")}"
                data-seller-messenger="${escapeHTML(product.seller_messenger || "")}"
              >Order Now ↗</button>
            </div>
          </div>
        </article>
      `;
    }).join("");

    productGrid.innerHTML = cards;

    productGrid.querySelectorAll(".product-gallery-thumb").forEach((thumb) => {
      thumb.addEventListener("click", () => {
        const card = thumb.closest(".product-card");
        const mainImage = card?.querySelector(".product-main-image");
        const imageSource = thumb.dataset.galleryImage;

        if (!mainImage || !imageSource) return;

        mainImage.src = imageSource;

        card.querySelectorAll(".product-gallery-thumb").forEach((item) => {
          item.classList.remove("is-active");
        });

        thumb.classList.add("is-active");
      });
    });

    bindProductLinks();
    bindDirectOrderButtons();
  } catch (error) {
    // Keep the existing static menu as the safe frontend fallback.
  }
};


const bindDirectOrderButtons = () => {
  document.querySelectorAll(".product-direct-order").forEach((button) => {
    button.addEventListener("click", () => {
      const product = button.dataset.product || "Food Item";
      const sellerName = button.dataset.sellerName || "Seller";
      const sellerPhone = button.dataset.sellerPhone || "";
      const sellerEmail = button.dataset.sellerEmail || "";
      const sellerMessenger = button.dataset.sellerMessenger || "";

      const message = [
        "Hello, I found your food item on Food Market.",
        "",
        `Product: ${product}`,
        "Quantity: 1",
        "",
        "Please confirm availability, final price, and order details."
      ].join("\n");

      const encodedMessage = encodeURIComponent(message);
      const actions = [];

      if (sellerMessenger) {
        actions.push(
          `<a class="btn btn-primary" href="${sellerMessenger}" target="_blank" rel="noopener">Facebook</a>`
        );
      }

      if (sellerEmail) {
        const subject = encodeURIComponent(`Food Market Order — ${product}`);
        actions.push(
          `<a class="btn btn-primary" href="mailto:${sellerEmail}?subject=${subject}&body=${encodedMessage}">Email</a>`
        );
      }

      if (sellerPhone) {
        actions.push(
          `<a class="btn btn-primary" href="sms:${sellerPhone}?body=${encodedMessage}">SMS</a>`
        );
      }

      actions.push(
        `<a class="btn btn-primary" href="#order" data-product="${product.replace(/"/g, "&quot;")}">Order Form</a>`
      );

      const existing = document.querySelector(".direct-order-panel");
      if (existing) existing.remove();

      const panel = document.createElement("div");
      panel.className = "direct-order-panel";
      panel.innerHTML = `
        <div class="direct-order-inner">
          <span class="tag">ORDER NOW</span>
          <h3>${product}</h3>
          <p>Contact ${sellerName} directly or use the simple order form.</p>
          <div class="direct-order-actions">${actions.join("")}</div>
          <small>${sellerPhone ? `Seller phone: ${sellerPhone}` : "Seller contact available through the options above."}</small>
        </div>
      `;

      document.body.appendChild(panel);

      panel.querySelector('[href="#order"]')?.addEventListener("click", () => {
        const productField = orderForm?.querySelector('[name="product"]');
        if (productField) productField.value = product;
        panel.remove();
      });
    });
  });
};

bindDirectOrderButtons();

loadMenuFromAPI();

orderForm?.addEventListener("submit", async (event) => {
  event.preventDefault();

  if (!formNote) return;

  const formData = new FormData(orderForm);
  const payload = Object.fromEntries(formData.entries());

  payload.quantity = Number(payload.quantity || 1);

  formNote.textContent = "Sending your inquiry...";
  formNote.style.color = "";

  const submitButton = orderForm.querySelector('button[type="submit"]');

  if (submitButton) {
    submitButton.disabled = true;
  }

  try {
    const response = await fetch("/api/orders", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Accept": "application/json"
      },
      body: JSON.stringify(payload)
    });

    const result = await response.json();

    if (!response.ok || !result.success) {
      throw new Error(result.error || "Unable to submit your inquiry.");
    }

    formNote.textContent =
      `Thank you, ${payload.name || "there"}! Your inquiry has been received. ` +
      `Reference: ${result.order_id}. Status: ${result.status}.`;

    formNote.style.color = "#c85c22";
  } catch (error) {
    formNote.textContent =
      error.message ||
      "We couldn't submit your inquiry right now. Please use the phone or email shown here to contact Food Market.";

    formNote.style.color = "#b33a2f";
  } finally {
    if (submitButton) {
      submitButton.disabled = false;
    }
  }
});

/* ==================================================
   PHASE 2 — PRODUCT INTERACTION
   ================================================== */

(() => {
  const reduceMotion = window.matchMedia(
    "(prefers-reduced-motion: reduce)"
  ).matches;

  if (reduceMotion) return;

  const finePointer = window.matchMedia(
    "(hover: hover) and (pointer: fine)"
  ).matches;

  if (!finePointer) return;

  // Product cards: subtle pointer-follow light.
  document.querySelectorAll(".product-card").forEach(card => {
    card.addEventListener("pointermove", event => {
      const rect = card.getBoundingClientRect();

      const x = ((event.clientX - rect.left) / rect.width) * 100;
      const y = ((event.clientY - rect.top) / rect.height) * 100;

      card.style.setProperty("--mx", `${x}%`);
      card.style.setProperty("--my", `${y}%`);
    });

    card.addEventListener("pointerleave", () => {
      card.style.setProperty("--mx", "50%");
      card.style.setProperty("--my", "50%");
    });
  });

  // Desktop CTA: restrained magnetic movement.
  document.querySelectorAll(".btn-primary").forEach(button => {
    button.addEventListener("pointermove", event => {
      const rect = button.getBoundingClientRect();

      const x = event.clientX - (rect.left + rect.width / 2);
      const y = event.clientY - (rect.top + rect.height / 2);

      const moveX = Math.max(-5, Math.min(5, x * 0.12));
      const moveY = Math.max(-4, Math.min(4, y * 0.12));

      button.style.setProperty("--mag-x", `${moveX}px`);
      button.style.setProperty("--mag-y", `${moveY}px`);
    });

    button.addEventListener("pointerleave", () => {
      button.style.setProperty("--mag-x", "0px");
      button.style.setProperty("--mag-y", "0px");
    });
  });
})();


/* ==================================================
   PHASE 3 — STORYTELLING MOTION
   ================================================== */

(() => {
  const reduceMotion = window.matchMedia(
    "(prefers-reduced-motion: reduce)"
  ).matches;

  const addStoryClass = (selector, className) => {
    document.querySelectorAll(selector).forEach(element => {
      element.classList.add("story-reveal", className);
    });
  };

  addStoryClass(".about .section-copy", "story-from-left");
  addStoryClass(".about .section-image", "story-from-right");

  document.querySelectorAll(".benefit").forEach(element => {
    element.classList.add("story-sequence");
  });

  document.querySelectorAll(".gallery-item").forEach(element => {
    element.classList.add("story-mask", "story-reveal");
  });

  document.querySelectorAll(".testimonial").forEach(element => {
    element.classList.add("story-reveal");
  });

  const orderForm = document.querySelector("#order-form");

  if (orderForm) {
    orderForm.classList.add("story-form", "story-reveal");
  }

  if (reduceMotion) {
    document.querySelectorAll(
      ".story-reveal, .story-sequence"
    ).forEach(element => {
      element.classList.add("story-visible");
    });

    return;
  }

  const storyObserver = new IntersectionObserver(
    entries => {
      entries.forEach(entry => {
        if (!entry.isIntersecting) return;

        entry.target.classList.add("story-visible");
        storyObserver.unobserve(entry.target);
      });
    },
    {
      threshold:0.14,
      rootMargin:"0px 0px -8% 0px"
    }
  );

  document.querySelectorAll(
    ".story-reveal, .story-sequence"
  ).forEach(element => {
    storyObserver.observe(element);
  });
})();


/* ==================================================
   PHASE 4-B — SIGNATURE MOTION
   ================================================== */

(() => {
  const hero = document.querySelector(".hero");
  const heroCard = document.querySelector(".hero-card");

  if (!hero || !heroCard) return;

  const reduceMotion = window.matchMedia(
    "(prefers-reduced-motion: reduce)"
  ).matches;

  const coarsePointer = window.matchMedia(
    "(hover: none), (pointer: coarse)"
  ).matches;

  if (reduceMotion || coarsePointer) return;

  let ticking = false;

  const updateHeroMotion = () => {
    const rect = hero.getBoundingClientRect();
    const viewportHeight = window.innerHeight || 1;

    const progress = Math.min(
      1,
      Math.max(0, -rect.top / (viewportHeight * 0.9))
    );

    const scale = 1 + progress * 0.045;
    const translateY = progress * -16;

    heroCard.style.setProperty(
      "--hero-scroll-scale",
      scale.toFixed(4)
    );

    heroCard.style.setProperty(
      "--hero-scroll-y",
      `${translateY.toFixed(2)}px`
    );

    ticking = false;
  };

  const requestHeroMotion = () => {
    if (ticking) return;

    ticking = true;
    window.requestAnimationFrame(updateHeroMotion);
  };

  window.addEventListener("scroll", requestHeroMotion, {
    passive:true
  });

  window.addEventListener("resize", requestHeroMotion, {
    passive:true
  });

  requestHeroMotion();
})();
