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

// Order inquiry form. Online submission is not connected yet.
const orderForm = document.querySelector("#order-form");
const formNote = document.querySelector("#form-note");

document.querySelectorAll(".product-card .text-link[data-product]").forEach((link) => {
  link.addEventListener("click", () => {
    const productField = orderForm?.querySelector('[name="product"]');
    const product = link.dataset.product;

    if (productField && product) {
      productField.value = product;
    }
  });
});

orderForm?.addEventListener("submit", (event) => {
  event.preventDefault();
  const name = new FormData(orderForm).get("name") || "there";
  formNote.textContent = `Thanks, ${name}! Your inquiry is prepared, but online submission is not connected yet. Please use the phone or email shown here to confirm your order.`;
  formNote.style.color = "#c85c22";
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
