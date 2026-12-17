// Small progressive enhancements & UI micro-interactions.
// Every page still works without JavaScript.
(function () {
  "use strict";

  // Translated text comes from the page (see tracker/context_processors.py);
  // the English text below is only a fallback.
  var STRINGS = {
    currencyPlaceholder: "Type a currency code or name",
    noCurrencies: "No matching currencies",
    chooseCurrency: "Choose a currency from the matching options.",
    convertsTo: "Auto-converts to %(amount)s (1 %(from)s = %(rate)s %(to)s)",
    convertsToAccount: "Auto-converts to %(amount)s on %(account)s (1 %(from)s = %(rate)s %(to)s)",
    willConvert: "Will auto-convert from %(from)s to %(to)s (1 %(from)s = %(rate)s %(to)s)",
    willConvertAccount: "Will auto-convert from %(from)s to %(to)s on %(account)s (1 %(from)s = %(rate)s %(to)s)",
    holdToConfirm: "Hold to confirm",
    keepHolding: "Keep holding...",
    holdLonger: "Hold a little longer",
    confirmed: "Confirmed!",
    working: "Working...",
    exporting: "Exporting...",
    exported: "Exported",
    clearSearch: "Clear search",
    favoriteAdd: "Add to favorites",
    favoriteRemove: "Remove from favorites"
  };
  try {
    var stringsEl = document.getElementById("bw-strings");
    if (stringsEl) Object.assign(STRINGS, JSON.parse(stringsEl.textContent));
  } catch (e) { /* keep the English fallback */ }

  function t(key, params) {
    return (STRINGS[key] || key).replace(/%\((\w+)\)s/g, function (match, name) {
      return params && params[name] !== undefined ? String(params[name]) : match;
    });
  }

  var reducedMotionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
  var finePointerQuery = window.matchMedia("(hover: hover) and (pointer: fine)");
  function prefersReducedMotion() { return reducedMotionQuery.matches; }
  function hasFinePointer() { return finePointerQuery.matches; }

  var errorSummary = document.querySelector("[data-error-summary]");
  if (errorSummary) errorSummary.focus();

  // =========================================================================
  // 1. TOGGLE SQUASH (Theme switch & elastic controls)
  // =========================================================================
  function syncThemeSwitches() {
    var isDark = document.documentElement.getAttribute("data-theme") === "dark";
    document.querySelectorAll("[data-theme-toggle]").forEach(function (btn) {
      btn.setAttribute("aria-checked", isDark ? "true" : "false");
    });
    var themeMeta = document.querySelector("meta[data-theme-color]");
    if (themeMeta) themeMeta.setAttribute("content", isDark ? "#181c19" : "#f7f6f0");
  }
  syncThemeSwitches();

  document.querySelectorAll("[data-theme-toggle]").forEach(function (button) {
    button.addEventListener("pointerdown", function () {
      button.classList.add("is-pressing");
    });
    ["pointerup", "pointercancel", "pointerleave"].forEach(function (ev) {
      button.addEventListener(ev, function () { button.classList.remove("is-pressing"); });
    });
    button.addEventListener("click", function () {
      var root = document.documentElement;
      var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      syncThemeSwitches();
      try { localStorage.setItem("bw-theme", next); } catch (e) { /* storage blocked */ }

      if (!prefersReducedMotion()) {
        var animClass = next === "dark" ? "is-squash-right" : "is-squash-left";
        document.querySelectorAll("[data-theme-toggle]").forEach(function (b) {
          b.classList.remove("is-squash-right", "is-squash-left", "is-pressing");
          void b.offsetWidth;
          b.classList.add(animClass);
          window.clearTimeout(b._squashTimer);
          b._squashTimer = window.setTimeout(function () {
            b.classList.remove("is-squash-right", "is-squash-left");
          }, 480);
        });
      }
    });
  });

  function triggerControlSquash(el) {
    if (!el || prefersReducedMotion()) return;
    el.classList.remove("is-squashed");
    void el.offsetWidth;
    el.classList.add("is-squashed");
    window.clearTimeout(el._squashTimer);
    el._squashTimer = window.setTimeout(function () {
      el.classList.remove("is-squashed");
    }, 420);
  }

  document.querySelectorAll("[data-toggle-squash]:not([data-theme-toggle])").forEach(function (el) {
    var input = el.querySelector("input[type='radio'], input[type='checkbox']");
    if (input) {
      input.addEventListener("change", function () { triggerControlSquash(el); });
    } else {
      el.addEventListener("click", function () { triggerControlSquash(el); });
    }
  });


  // =========================================================================
  // 2. HOLD TO CONFIRM (Destructive delete protection)
  // =========================================================================
  document.querySelectorAll("[data-hold-confirm]").forEach(function (button) {
    var form = button.closest("form");
    var hint = form && form.parentElement ? form.parentElement.querySelector("[data-hold-hint]") : null;
    var defaultHint = hint ? hint.textContent : t("holdToConfirm");
    var duration = parseInt(button.getAttribute("data-hold-ms") || "900", 10);
    var holding = false;
    var confirmed = false;
    var rafId = null;
    var startTime = 0;

    function setProgress(p) {
      button.style.setProperty("--hold-p", String(Math.max(0, Math.min(1, p))));
    }

    function updateHint(text, active) {
      if (!hint) return;
      hint.textContent = text;
      hint.classList.toggle("is-active", Boolean(active));
    }

    function finishHold() {
      confirmed = true;
      holding = false;
      window.cancelAnimationFrame(rafId);
      setProgress(1);
      button.classList.remove("is-holding", "is-hold-cancel");
      button.classList.add("is-confirmed");
      updateHint(t("confirmed"), true);
      window.setTimeout(function () {
        if (form) form.submit();
      }, prefersReducedMotion() ? 40 : 230);
    }

    function step(now) {
      if (!holding) return;
      var p = Math.min(1, (now - startTime) / duration);
      setProgress(p);
      if (p >= 1) {
        finishHold();
      } else {
        rafId = window.requestAnimationFrame(step);
      }
    }

    function startHold(event) {
      if (confirmed || holding) return;
      if (event && event.type === "pointerdown" && event.button !== 0) return;
      holding = true;
      startTime = performance.now();
      button.classList.remove("is-hold-cancel");
      button.classList.add("is-holding");
      updateHint(t("keepHolding"), true);
      rafId = window.requestAnimationFrame(step);
    }

    function cancelHold(showWarn) {
      if (!holding || confirmed) return;
      holding = false;
      window.cancelAnimationFrame(rafId);
      button.classList.remove("is-holding");
      setProgress(0);
      if (showWarn) {
        button.classList.remove("is-hold-cancel");
        void button.offsetWidth;
        button.classList.add("is-hold-cancel");
        updateHint(t("holdLonger"), true);
        window.clearTimeout(button._hintTimer);
        button._hintTimer = window.setTimeout(function () {
          button.classList.remove("is-hold-cancel");
          updateHint(defaultHint, false);
        }, 1200);
      } else {
        updateHint(defaultHint, false);
      }
    }

    button.addEventListener("click", function (event) {
      if (!confirmed) {
        event.preventDefault();
        if (!holding) {
          button.classList.remove("is-hold-cancel");
          void button.offsetWidth;
          button.classList.add("is-hold-cancel");
          updateHint(t("holdLonger"), true);
          window.clearTimeout(button._hintTimer);
          button._hintTimer = window.setTimeout(function () {
            button.classList.remove("is-hold-cancel");
            updateHint(defaultHint, false);
          }, 1200);
        }
      }
    });

    button.addEventListener("pointerdown", startHold);
    button.addEventListener("pointerup", function () { cancelHold(true); });
    button.addEventListener("pointerleave", function () { cancelHold(true); });
    button.addEventListener("pointercancel", function () { cancelHold(false); });

    button.addEventListener("keydown", function (event) {
      if ((event.key === "Enter" || event.key === " ") && !event.repeat) {
        event.preventDefault();
        startHold(event);
      }
    });
    button.addEventListener("keyup", function (event) {
      if (event.key === "Enter" || event.key === " ") {
        cancelHold(true);
      }
    });
    button.addEventListener("blur", function () { cancelHold(false); });
  });

  // =========================================================================
  // 3. MAGNETIC BUTTON (Cursor-attracted primary CTAs)
  // =========================================================================
  if (hasFinePointer() && !prefersReducedMotion()) {
    document.querySelectorAll("[data-magnetic]").forEach(function (el) {
      var strength = parseFloat(el.getAttribute("data-magnetic")) || 0.28;
      var maxShift = strength < 0.22 ? 4.5 : 7.5;
      var cx = 0, cy = 0, tx = 0, ty = 0;
      var raf = null;

      function animate() {
        cx += (tx - cx) * 0.24;
        cy += (ty - cy) * 0.24;
        el.style.setProperty("--mag-x", cx.toFixed(2) + "px");
        el.style.setProperty("--mag-y", cy.toFixed(2) + "px");
        if (Math.abs(tx - cx) > 0.08 || Math.abs(ty - cy) > 0.08) {
          raf = window.requestAnimationFrame(animate);
        } else {
          raf = null;
        }
      }

      el.addEventListener("pointerenter", function () {
        el.classList.remove("is-magnetic-return");
        el.classList.add("is-magnetic-active");
      });

      el.addEventListener("pointermove", function (event) {
        var rect = el.getBoundingClientRect();
        var dx = (event.clientX - (rect.left + rect.width / 2)) * strength;
        var dy = (event.clientY - (rect.top + rect.height / 2)) * strength;
        tx = Math.max(-maxShift, Math.min(maxShift, dx));
        ty = Math.max(-maxShift, Math.min(maxShift, dy));
        if (!raf) raf = window.requestAnimationFrame(animate);
      });

      function resetMagnetic() {
        if (raf) { window.cancelAnimationFrame(raf); raf = null; }
        tx = 0; ty = 0; cx = 0; cy = 0;
        el.classList.remove("is-magnetic-active");
        el.classList.add("is-magnetic-return");
        el.style.setProperty("--mag-x", "0px");
        el.style.setProperty("--mag-y", "0px");
      }

      el.addEventListener("pointerleave", resetMagnetic);
      el.addEventListener("blur", resetMagnetic);
    });
  }

  // =========================================================================
  // 4. TAP PILL GLIDE (Sidebar nav, EN/RU switcher, Expense/Income toggle)
  // =========================================================================
  var NAV_PILL_KEY = "bw-nav-pill-rect";

  function movePill(pill, target, container, instant) {
    if (!pill || !target || !container) return;
    var cRect = container.getBoundingClientRect();
    var tRect = target.getBoundingClientRect();
    if (!tRect.width && !tRect.height) return;
    var x = tRect.left - cRect.left + container.scrollLeft;
    var y = tRect.top - cRect.top + container.scrollTop;
    if (instant) pill.classList.remove("is-animated");
    pill.style.width = tRect.width + "px";
    pill.style.height = tRect.height + "px";
    pill.style.transform = "translate3d(" + x.toFixed(1) + "px, " + y.toFixed(1) + "px, 0)";
    pill.classList.add("is-ready");
    if (instant) {
      void pill.offsetWidth;
      pill.classList.add("is-animated");
    }
  }

  document.querySelectorAll("[data-pill-glide]").forEach(function (container) {
    var pill = document.createElement("span");
    pill.className = "glide-pill";
    pill.setAttribute("aria-hidden", "true");
    container.insertBefore(pill, container.firstChild);
    container.classList.add("has-glide-pill");

    // 4a. Sidebar vertical navigation pill + hover follower + cross-page glide
    if (container.classList.contains("nav")) {
      var hoverPill = document.createElement("span");
      hoverPill.className = "glide-hover-pill";
      hoverPill.setAttribute("aria-hidden", "true");
      container.insertBefore(hoverPill, pill);

      var activeLink = container.querySelector(".nav-link.active");
      var restored = false;

      if (activeLink && !prefersReducedMotion()) {
        try {
          var savedRaw = sessionStorage.getItem(NAV_PILL_KEY);
          if (savedRaw) {
            var saved = JSON.parse(savedRaw);
            sessionStorage.removeItem(NAV_PILL_KEY);
            if (saved && (Date.now() - saved.ts) < 3500) {
              pill.style.width = saved.w + "px";
              pill.style.height = saved.h + "px";
              pill.style.transform = "translate3d(" + saved.x + "px, " + saved.y + "px, 0)";
              pill.classList.add("is-ready");
              void pill.offsetWidth;
              pill.classList.add("is-animated");
              window.requestAnimationFrame(function () {
                movePill(pill, activeLink, container, false);
              });
              restored = true;
            }
          }
        } catch (e) { /* ignore storage errors */ }
      }

      if (activeLink && !restored) {
        movePill(pill, activeLink, container, true);
      }

      container.querySelectorAll(".nav-link").forEach(function (link) {
        link.addEventListener("pointerenter", function () {
          if (link.classList.contains("active")) {
            hoverPill.style.opacity = "0";
            return;
          }
          movePill(hoverPill, link, container, false);
          hoverPill.style.opacity = "1";
        });
        link.addEventListener("click", function () {
          var cRect = container.getBoundingClientRect();
          var fromEl = activeLink || link;
          var fRect = fromEl.getBoundingClientRect();
          try {
            sessionStorage.setItem(NAV_PILL_KEY, JSON.stringify({
              x: fRect.left - cRect.left + container.scrollLeft,
              y: fRect.top - cRect.top + container.scrollTop,
              w: fRect.width,
              h: fRect.height,
              ts: Date.now()
            }));
          } catch (e) { /* ignore */ }
          movePill(pill, link, container, false);
        });
      });

      container.addEventListener("pointerleave", function () {
        hoverPill.style.opacity = "0";
      });

      if (typeof ResizeObserver === "function") {
        new ResizeObserver(function () {
          var current = container.querySelector(".nav-link.active");
          if (current) movePill(pill, current, container, true);
        }).observe(container);
      }
      return;
    }

    // 4b. Language switch (EN / RU) horizontal pill glide
    if (container.classList.contains("lang-switch")) {
      var activeLang = container.querySelector(".lang-option.active");
      if (activeLang) movePill(pill, activeLang, container, true);

      container.querySelectorAll(".lang-option").forEach(function (btn) {
        btn.addEventListener("click", function (event) {
          if (btn.classList.contains("active") || prefersReducedMotion()) return;
          event.preventDefault();
          container.querySelectorAll(".lang-option").forEach(function (b) {
            b.classList.toggle("active", b === btn);
            b.setAttribute("aria-pressed", b === btn ? "true" : "false");
          });
          movePill(pill, btn, container, false);
          var hidden = container.querySelector("input[data-lang-submit]");
          if (!hidden) {
            hidden = document.createElement("input");
            hidden.type = "hidden";
            hidden.name = "language";
            hidden.setAttribute("data-lang-submit", "1");
            container.appendChild(hidden);
          }
          hidden.value = btn.value;
          window.setTimeout(function () { container.submit(); }, 220);
        });
      });

      if (typeof ResizeObserver === "function") {
        new ResizeObserver(function () {
          var current = container.querySelector(".lang-option.active");
          if (current) movePill(pill, current, container, true);
        }).observe(container);
      }
      return;
    }

    // 4c. Transaction form segmented control (Expense / Income)
    if (container.classList.contains("segmented")) {
      function syncSegmented(instant) {
        var checked = container.querySelector("input[type='radio']:checked");
        var label = checked && checked.closest(".segment");
        if (checked) container.setAttribute("data-active-kind", checked.value);
        if (label) movePill(pill, label, container, instant);
      }
      syncSegmented(true);
      container.querySelectorAll("input[type='radio']").forEach(function (radio) {
        radio.addEventListener("change", function () { syncSegmented(false); });
      });
      if (typeof ResizeObserver === "function") {
        new ResizeObserver(function () { syncSegmented(true); }).observe(container);
      }
    }
  });

  // =========================================================================
  // 5. SKELETON HANDOFF (Arrival shimmer reveal & departure loading state)
  // =========================================================================
  var skeletonRoot = document.querySelector("[data-skeleton-handoff]");
  if (skeletonRoot && !prefersReducedMotion()) {
    var handoffTargets = skeletonRoot.querySelectorAll(
      ".kpi, .grid-dashboard > .card, .currency-report > .card, .content > .card, " +
      ".content > section.card, .account-card, .budget-card, .table-card, " +
      ".form-card, .detail-layout > .card, .ledger-sample, .budget-total"
    );
    var seen = [];
    handoffTargets.forEach(function (el) {
      if (seen.indexOf(el) === -1) seen.push(el);
    });

    seen.forEach(function (el, index) {
      el.classList.add("sk-item", "is-sk-pending");
      var delay = Math.min(index * 36, 220) + 90;
      window.setTimeout(function () {
        el.classList.remove("is-sk-pending");
        el.classList.add("is-sk-reveal");
        window.setTimeout(function () { el.classList.remove("sk-item", "is-sk-reveal"); }, 460);
      }, delay);
    });

    // Subtle skeleton transition when navigating to another internal page
    document.addEventListener("click", function (event) {
      if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      var link = event.target.closest("a[href]");
      if (!link) return;
      if (link.hasAttribute("data-export-link") || link.hasAttribute("download")) return;
      if (link.target && link.target !== "_self") return;
      var href = link.getAttribute("href");
      if (!href || href.charAt(0) === "#" || href.indexOf("javascript:") === 0) return;
      try {
        var url = new URL(link.href, window.location.href);
        if (url.origin !== window.location.origin) return;
        if (url.pathname === window.location.pathname && url.search === window.location.search && url.hash) return;
      } catch (e) { return; }
      skeletonRoot.classList.add("is-skeleton-leaving");
    });

    window.addEventListener("pageshow", function () {
      skeletonRoot.classList.remove("is-skeleton-leaving");
    });
  }

  // =========================================================================
  // 6. BUTTON TO PROGRESS (Form submits & Export download morph)
  // =========================================================================
  function upgradeProgressButton(button) {
    if (!button || button.classList.contains("btn-prog-host")) return;
    button.classList.add("btn-prog-host");

    var labelWrap = document.createElement("span");
    labelWrap.className = "btn-prog-label";
    while (button.firstChild) {
      labelWrap.appendChild(button.firstChild);
    }
    button.appendChild(labelWrap);

    var statusWrap = document.createElement("span");
    statusWrap.className = "btn-prog-status";
    statusWrap.setAttribute("aria-hidden", "true");
    statusWrap.innerHTML = '<span class="btn-prog-spinner"></span><span class="btn-prog-text"></span>';
    button.appendChild(statusWrap);

    var track = document.createElement("span");
    track.className = "btn-prog-track";
    track.setAttribute("aria-hidden", "true");
    track.innerHTML = '<span class="btn-prog-bar"></span>';
    button.appendChild(track);
  }

  var progressButtons = document.querySelectorAll("[data-btn-progress]");
  progressButtons.forEach(function (button) {
    upgradeProgressButton(button);
    var form = button.closest("form");
    if (!form || form._btnProgressBound) return;
    form._btnProgressBound = true;
    var lastClicked = null;

    form.querySelectorAll("[data-btn-progress]").forEach(function (b) {
      b.addEventListener("click", function () { lastClicked = b; });
    });

    form.addEventListener("submit", function (event) {
      if (event.defaultPrevented) return;
      var targetBtn = (event.submitter && event.submitter.hasAttribute("data-btn-progress"))
        ? event.submitter
        : (lastClicked || form.querySelector("[data-btn-progress]"));
      if (!targetBtn) return;

      upgradeProgressButton(targetBtn);
      var rect = targetBtn.getBoundingClientRect();
      if (rect.width) targetBtn.style.minWidth = Math.ceil(rect.width) + "px";
      var textEl = targetBtn.querySelector(".btn-prog-text");
      if (textEl) textEl.textContent = t("working");
      targetBtn.classList.add("is-loading", "is-indeterminate");
      targetBtn.setAttribute("aria-busy", "true");
      if (skeletonRoot && !prefersReducedMotion()) {
        skeletonRoot.classList.add("is-skeleton-leaving");
      }
    });
  });

  // Export dropdown -> morphs Export button into real progress bar -> checkmark
  var exportBtn = document.querySelector("[data-export-progress]");
  if (exportBtn) {
    upgradeProgressButton(exportBtn);
    var exportSpinnerHtml = '<span class="btn-prog-spinner"></span><span class="btn-prog-text"></span>';
    var exportCheckHtml = '<svg class="icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 6 9 17l-5-5"/></svg><span class="btn-prog-text"></span>';

    document.querySelectorAll("[data-export-link]").forEach(function (link) {
      link.addEventListener("click", function () {
        var dropdown = exportBtn.closest("[data-dropdown]");
        if (dropdown) {
          dropdown.classList.remove("is-open");
          exportBtn.setAttribute("aria-expanded", "false");
        }

        window.clearTimeout(exportBtn._doneTimer);
        window.clearTimeout(exportBtn._resetTimer);
        window.cancelAnimationFrame(exportBtn._progRaf);

        var rect = exportBtn.getBoundingClientRect();
        if (rect.width) exportBtn.style.minWidth = Math.max(Math.ceil(rect.width), 132) + "px";

        var statusWrap = exportBtn.querySelector(".btn-prog-status");
        statusWrap.innerHTML = exportSpinnerHtml;
        statusWrap.querySelector(".btn-prog-text").textContent = t("exporting");

        exportBtn.classList.remove("is-done", "is-indeterminate");
        exportBtn.classList.add("is-loading");
        exportBtn.setAttribute("aria-busy", "true");

        var start = performance.now();
        var dur = 680;
        function tickExport(now) {
          var p = Math.min(1, (now - start) / dur);
          var eased = 1 - Math.pow(1 - p, 3);
          exportBtn.style.setProperty("--prog-p", eased.toFixed(3));
          if (p < 1) {
            exportBtn._progRaf = window.requestAnimationFrame(tickExport);
          } else {
            exportBtn.classList.remove("is-loading");
            exportBtn.classList.add("is-done");
            exportBtn.removeAttribute("aria-busy");
            statusWrap.innerHTML = exportCheckHtml;
            statusWrap.querySelector(".btn-prog-text").textContent = t("exported");
            exportBtn._resetTimer = window.setTimeout(function () {
              exportBtn.classList.remove("is-done");
              exportBtn.style.minWidth = "";
              exportBtn.style.setProperty("--prog-p", "0");
            }, 1600);
          }
        }
        exportBtn._progRaf = window.requestAnimationFrame(tickExport);
      });
    });
  }

  window.addEventListener("pageshow", function () {
    document.querySelectorAll(".btn-prog-host").forEach(function (btn) {
      btn.classList.remove("is-loading", "is-indeterminate", "is-done");
      btn.removeAttribute("aria-busy");
      btn.style.minWidth = "";
    });
  });

  // =========================================================================
  // 7. ORIGIN AWARE MENUS (Dropdown, Currency Popover, Combobox, Filters)
  // =========================================================================
  function setMenuOrigin(menuEl, triggerEl) {
    if (!menuEl || !triggerEl) return;
    var tRect = triggerEl.getBoundingClientRect();
    var mRect = menuEl.getBoundingClientRect();
    if (!mRect.width || !mRect.height) return;
    var ox = Math.max(0, Math.min(mRect.width, (tRect.left + tRect.width / 2) - mRect.left));
    var oy = (tRect.top + tRect.height / 2) < mRect.top ? 0 : mRect.height;
    menuEl.style.setProperty("--menu-origin", ox.toFixed(1) + "px " + oy.toFixed(1) + "px");
  }

  // Dropdown menus (Export)
  document.querySelectorAll("[data-dropdown]").forEach(function (dropdown) {
    var toggle = dropdown.querySelector("[data-dropdown-toggle]");
    var menu = dropdown.querySelector(".dropdown-menu");
    if (menu) {
      menu.querySelectorAll("a, button").forEach(function (item, i) {
        item.style.setProperty("--item-i", String(i));
      });
    }
    toggle.addEventListener("click", function (e) {
      e.stopPropagation();
      var willOpen = !dropdown.classList.contains("is-open");
      document.querySelectorAll("[data-dropdown].is-open").forEach(function (other) {
        if (other !== dropdown) {
          other.classList.remove("is-open");
          var ot = other.querySelector("[data-dropdown-toggle]");
          if (ot) ot.setAttribute("aria-expanded", "false");
        }
      });
      if (willOpen && menu) setMenuOrigin(menu, toggle);
      dropdown.classList.toggle("is-open", willOpen);
      toggle.setAttribute("aria-expanded", willOpen ? "true" : "false");
    });
  });

  document.addEventListener("click", function () {
    document.querySelectorAll("[data-dropdown].is-open").forEach(function (d) {
      d.classList.remove("is-open");
      var tBtn = d.querySelector("[data-dropdown-toggle]");
      if (tBtn) tBtn.setAttribute("aria-expanded", "false");
    });
  });

  // Dashboard currency switcher (<details>) with smooth origin-aware open/close
  function closeOriginDetails(details) {
    if (!details || !details.open || details.classList.contains("is-menu-closing")) return;
    if (prefersReducedMotion()) {
      details.classList.remove("is-menu-open", "is-menu-closing");
      details.removeAttribute("open");
      return;
    }
    details.classList.remove("is-menu-open");
    details.classList.add("is-menu-closing");
    window.clearTimeout(details._closeTimer);
    details._closeTimer = window.setTimeout(function () {
      details.classList.remove("is-menu-closing");
      details.removeAttribute("open");
    }, 180);
  }

  document.querySelectorAll("details.currency-switcher[data-origin-menu='details']").forEach(function (details) {
    var summary = details.querySelector("summary");
    var popover = details.querySelector(".currency-switcher-popover");
    if (!summary || !popover) return;

    summary.addEventListener("click", function (event) {
      event.preventDefault();
      if (details.open && !details.classList.contains("is-menu-closing")) {
        closeOriginDetails(details);
      } else {
        window.clearTimeout(details._closeTimer);
        details.classList.remove("is-menu-closing");
        details.setAttribute("open", "");
        setMenuOrigin(popover, summary);
        window.requestAnimationFrame(function () {
          details.classList.add("is-menu-open");
        });
      }
    });
  });

  document.addEventListener("click", function (event) {
    document.querySelectorAll("details.currency-switcher[open]").forEach(function (el) {
      if (!el.contains(event.target)) closeOriginDetails(el);
    });
  });

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") {
      document.querySelectorAll("[data-dropdown].is-open").forEach(function (d) {
        d.classList.remove("is-open");
        var tBtn = d.querySelector("[data-dropdown-toggle]");
        if (tBtn) tBtn.setAttribute("aria-expanded", "false");
      });
      document.querySelectorAll("details.currency-switcher[open]").forEach(function (el) {
        closeOriginDetails(el);
      });
    }
  });

  // Collapsible filter panel with origin anchored to toggle button
  document.querySelectorAll("[data-collapse-toggle]").forEach(function (button) {
    var panel = document.getElementById(button.getAttribute("data-collapse-toggle"));
    if (!panel) return;
    button.addEventListener("click", function () {
      var open = !panel.classList.contains("is-open");
      panel.classList.toggle("is-open", open);
      if (open) setMenuOrigin(panel, button);
      button.setAttribute("aria-expanded", open ? "true" : "false");
    });
  });

  // =========================================================================
  // 8. SEARCH EXPAND (Dashboard compact pill & Transactions expanding bar)
  // =========================================================================
  var primarySearchExpand = null;

  document.querySelectorAll("[data-search-expand]").forEach(function (box) {
    var mode = box.getAttribute("data-search-expand");
    var input = box.querySelector("input[type='search'], input[type='text']");
    var trigger = box.querySelector("[data-search-trigger]");
    var clearBtn = box.querySelector("[data-search-clear]");
    if (!input) return;
    if (!primarySearchExpand) primarySearchExpand = { box: box, input: input, mode: mode };

    function syncClear() {
      var hasVal = Boolean(input.value.trim());
      box.classList.toggle("has-value", hasVal);
      if (clearBtn) clearBtn.hidden = !hasVal;
    }

    function expand(focusInput) {
      box.classList.add("is-expanded");
      if (trigger) trigger.setAttribute("aria-expanded", "true");
      if (focusInput) {
        window.setTimeout(function () { input.focus(); }, mode === "compact" ? 60 : 0);
      }
    }

    function collapseIfEmpty() {
      if (input.value.trim()) return;
      box.classList.remove("is-expanded");
      if (trigger) trigger.setAttribute("aria-expanded", "false");
    }

    syncClear();
    if (input.value.trim()) expand(false);

    if (trigger) {
      trigger.addEventListener("click", function () {
        if (!box.classList.contains("is-expanded")) {
          expand(true);
        } else if (input.value.trim() && box.tagName === "FORM") {
          box.submit();
        } else {
          collapseIfEmpty();
        }
      });
    }

    input.addEventListener("focus", function () { expand(false); });
    input.addEventListener("input", syncClear);
    input.addEventListener("blur", function () {
      window.setTimeout(function () {
        if (!box.contains(document.activeElement)) collapseIfEmpty();
      }, 140);
    });
    input.addEventListener("keydown", function (event) {
      if (event.key === "Escape") {
        if (input.value) {
          input.value = "";
          syncClear();
        } else {
          input.blur();
          collapseIfEmpty();
        }
      }
    });

    if (clearBtn) {
      clearBtn.addEventListener("click", function () {
        input.value = "";
        syncClear();
        input.focus();
      });
    }

    if (mode === "compact") {
      document.addEventListener("click", function (event) {
        if (!box.contains(event.target)) collapseIfEmpty();
      });
    }
  });

  // Global "/" shortcut smoothly expands and focuses the search bar
  document.addEventListener("keydown", function (event) {
    if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
    var active = document.activeElement;
    if (active && (/^(INPUT|TEXTAREA|SELECT)$/.test(active.tagName) || active.isContentEditable)) return;
    if (!primarySearchExpand) return;
    event.preventDefault();
    primarySearchExpand.box.classList.add("is-expanded");
    var trig = primarySearchExpand.box.querySelector("[data-search-trigger]");
    if (trig) trig.setAttribute("aria-expanded", "true");
    primarySearchExpand.input.focus();
  });

  // =========================================================================
  // 9. VELOCITY TILT (3D pointer-velocity perspective tilt + specular sheen)
  // =========================================================================
  if (hasFinePointer() && !prefersReducedMotion()) {
    document.querySelectorAll("[data-velocity-tilt]").forEach(function (card) {
      var intensity = parseFloat(card.getAttribute("data-velocity-tilt")) || 1;
      var rx = 0, ry = 0;
      var baseRx = 0, baseRy = 0;
      var kickRx = 0, kickRy = 0;
      var lastX = null, lastY = null, lastT = 0;
      var hovering = false;
      var raf = null;

      function clamp(v, limit) {
        return Math.max(-limit, Math.min(limit, v));
      }

      function tick() {
        kickRx *= 0.84;
        kickRy *= 0.84;
        var targetRx = hovering ? clamp(baseRx + kickRx, 9.5 * intensity) : 0;
        var targetRy = hovering ? clamp(baseRy + kickRy, 9.5 * intensity) : 0;
        rx += (targetRx - rx) * 0.16;
        ry += (targetRy - ry) * 0.16;

        card.style.setProperty("--tilt-x", rx.toFixed(2) + "deg");
        card.style.setProperty("--tilt-y", ry.toFixed(2) + "deg");

        var speed = Math.abs(kickRx) + Math.abs(kickRy);
        var sheen = hovering ? Math.min(1, 0.42 + speed * 0.08) : 0;
        card.style.setProperty("--tilt-sheen", sheen.toFixed(2));

        var stillMoving =
          hovering ||
          Math.abs(rx) > 0.03 ||
          Math.abs(ry) > 0.03 ||
          Math.abs(kickRx) > 0.03 ||
          Math.abs(kickRy) > 0.03;

        if (stillMoving) {
          raf = window.requestAnimationFrame(tick);
        } else {
          card.style.setProperty("--tilt-x", "0deg");
          card.style.setProperty("--tilt-y", "0deg");
          card.style.setProperty("--tilt-sheen", "0");
          raf = null;
        }
      }

      card.addEventListener("pointerenter", function (event) {
        hovering = true;
        lastX = event.clientX;
        lastY = event.clientY;
        lastT = performance.now();
        card.style.setProperty("--tilt-lift", (-2 * intensity).toFixed(1) + "px");
        if (!raf) raf = window.requestAnimationFrame(tick);
      });

      card.addEventListener("pointermove", function (event) {
        var rect = card.getBoundingClientRect();
        if (!rect.width || !rect.height) return;
        var px = (event.clientX - rect.left) / rect.width;
        var py = (event.clientY - rect.top) / rect.height;
        card.style.setProperty("--tilt-gx", (px * 100).toFixed(1) + "%");
        card.style.setProperty("--tilt-gy", (py * 100).toFixed(1) + "%");

        baseRx = (0.5 - py) * 5.2 * intensity;
        baseRy = (px - 0.5) * 6.0 * intensity;

        var now = performance.now();
        var dt = Math.max(8, now - lastT);
        if (lastX !== null) {
          var vx = (event.clientX - lastX) / dt; // px/ms
          var vy = (event.clientY - lastY) / dt;
          kickRy = clamp(kickRy + vx * 3.8 * intensity, 6.5 * intensity);
          kickRx = clamp(kickRx - vy * 3.4 * intensity, 6.5 * intensity);
        }
        lastX = event.clientX;
        lastY = event.clientY;
        lastT = now;
        if (!raf) raf = window.requestAnimationFrame(tick);
      });

      card.addEventListener("pointerleave", function () {
        hovering = false;
        baseRx = 0; baseRy = 0;
        lastX = null; lastY = null;
        card.style.setProperty("--tilt-lift", "0px");
        if (!raf) raf = window.requestAnimationFrame(tick);
      });
    });
  }

  // =========================================================================
  // 10. LIQUID HEART (Animated wave-fill favorite toggle with persistence)
  // =========================================================================
  var favStorageKey = "bw-favorites-v1:" + (document.body.getAttribute("data-user") || "anon");
  var favorites = {};
  try {
    var rawFav = localStorage.getItem(favStorageKey);
    if (rawFav) favorites = JSON.parse(rawFav) || {};
  } catch (e) { favorites = {}; }

  function saveFavorites() {
    try { localStorage.setItem(favStorageKey, JSON.stringify(favorites)); } catch (e) { /* ignore */ }
  }

  function applyHeartState(btn, liked, animate) {
    btn.classList.toggle("is-liked", liked);
    btn.setAttribute("aria-pressed", liked ? "true" : "false");
    var label = liked ? t("favoriteRemove") : t("favoriteAdd");
    btn.setAttribute("aria-label", label);
    btn.setAttribute("title", label);
    if (animate && liked && !prefersReducedMotion()) {
      btn.classList.remove("is-animating");
      void btn.offsetWidth;
      btn.classList.add("is-animating");
      window.clearTimeout(btn._heartTimer);
      btn._heartTimer = window.setTimeout(function () {
        btn.classList.remove("is-animating");
      }, 900);
    } else if (!liked) {
      btn.classList.remove("is-animating");
    }
  }

  document.querySelectorAll("[data-liquid-heart]").forEach(function (btn) {
    var key = btn.getAttribute("data-heart-key");
    if (!key) return;
    applyHeartState(btn, Boolean(favorites[key]), false);

    btn.addEventListener("click", function (event) {
      event.preventDefault();
      event.stopPropagation();
      var next = !favorites[key];
      if (next) favorites[key] = 1;
      else delete favorites[key];
      saveFavorites();

      document.querySelectorAll('[data-liquid-heart][data-heart-key="' + key + '"]').forEach(function (peer) {
        applyHeartState(peer, next, true);
      });
    });
  });

  // =========================================================================
  // 11. SCROLL-TRIGGERED FILLS & REVEALS (Charts, Bars, Progress & Lists)
  // =========================================================================
  var scrollRevealTargets = document.querySelectorAll("[data-scroll-reveal]");
  if (scrollRevealTargets.length && !prefersReducedMotion() && typeof IntersectionObserver === "function") {
    var pageBootTime = performance.now();

    scrollRevealTargets.forEach(function (el) {
      var mode = el.getAttribute("data-scroll-reveal");
      if (mode === "list") {
        el.querySelectorAll(".txn-item-row, .cat-row, .table tbody tr").forEach(function (item, i) {
          item.style.setProperty("--reveal-i", String(Math.min(i, 10)));
        });
      } else if (mode === "cards") {
        el.querySelectorAll(".account-chip, .policy-card, .feature").forEach(function (item, i) {
          item.style.setProperty("--reveal-i", String(Math.min(i, 8)));
        });
      }
    });

    document.documentElement.classList.add("has-scroll-reveal");

    function triggerReveal(target, observer) {
      if (target.classList.contains("is-in-view")) return;
      observer.unobserve(target);
      var elapsed = performance.now() - pageBootTime;
      var wait = elapsed < 260 ? Math.max(40, 260 - elapsed) : 0;
      window.setTimeout(function () {
        window.requestAnimationFrame(function () {
          target.classList.add("is-in-view");
        });
      }, wait);
    }

    var chartObserver = new IntersectionObserver(function (entries, obs) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) triggerReveal(entry.target, obs);
      });
    }, { threshold: 0.28, rootMargin: "0px 0px -24px 0px" });

    var generalObserver = new IntersectionObserver(function (entries, obs) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) triggerReveal(entry.target, obs);
      });
    }, { threshold: 0.12, rootMargin: "0px 0px -24px 0px" });

    scrollRevealTargets.forEach(function (el) {
      var mode = el.getAttribute("data-scroll-reveal");
      if (mode === "donut" || mode === "bars") {
        chartObserver.observe(el);
      } else {
        generalObserver.observe(el);
      }
    });
  }

  // =========================================================================
  // 12. INTERACTIVE 6-MONTH BAR CHART TOOLTIPS (Income / Expenses / Savings)
  // =========================================================================
  document.querySelectorAll("[data-bar-chart]").forEach(function (chart) {
    var tooltip = chart.querySelector("[data-bar-tooltip]");
    var triggers = chart.querySelectorAll("[data-bar-trigger]");
    if (!tooltip || !triggers.length) return;

    var labelIncome = chart.getAttribute("data-label-income") || "Income";
    var labelExpense = chart.getAttribute("data-label-expense") || "Expenses";
    var labelSavings = chart.getAttribute("data-label-savings") || "Net savings";
    var labelHint = chart.getAttribute("data-label-hint") || "Click to view transactions";
    var activeTrigger = null;

    function buildRow(dotClass, label, value, valClass, focused) {
      var row = document.createElement("div");
      row.className = "bar-tip-row" + (focused ? " is-focus" : "");
      var left = document.createElement("span");
      left.className = "bar-tip-row-label";
      var dot = document.createElement("span");
      dot.className = "bar-tip-dot " + dotClass;
      var text = document.createElement("span");
      text.textContent = label;
      left.appendChild(dot);
      left.appendChild(text);
      var strong = document.createElement("strong");
      if (valClass) strong.className = valClass;
      strong.textContent = value;
      row.appendChild(left);
      row.appendChild(strong);
      return row;
    }

    function showTooltip(trigger) {
      activeTrigger = trigger;
      triggers.forEach(function (el) { el.classList.toggle("is-active", el === trigger); });

      var kind = trigger.getAttribute("data-bar-kind");
      var month = trigger.getAttribute("data-bar-month") || "";
      var income = trigger.getAttribute("data-bar-income") || "";
      var expense = trigger.getAttribute("data-bar-expense") || "";
      var net = trigger.getAttribute("data-bar-net") || "";
      var netSign = trigger.getAttribute("data-bar-net-sign") || "neutral";

      tooltip.textContent = "";
      var head = document.createElement("div");
      head.className = "bar-tip-head";
      var titleSpan = document.createElement("span");
      titleSpan.textContent = month;
      head.appendChild(titleSpan);
      tooltip.appendChild(head);

      var rows = document.createElement("div");
      rows.className = "bar-tip-rows";
      rows.appendChild(buildRow("bar-tip-dot-income", labelIncome, income, "bar-tip-val-income", kind === "income"));
      rows.appendChild(buildRow("bar-tip-dot-expense", labelExpense, expense, "bar-tip-val-expense", kind === "expense"));
      var div = document.createElement("div");
      div.className = "bar-tip-divider";
      rows.appendChild(div);
      var netClass = netSign === "deficit" ? "bar-tip-val-deficit" : (netSign === "income" ? "bar-tip-val-income" : "");
      rows.appendChild(buildRow("bar-tip-dot-savings", labelSavings, net, netClass, false));
      tooltip.appendChild(rows);

      var hint = document.createElement("div");
      hint.className = "bar-tip-hint";
      hint.textContent = labelHint;
      tooltip.appendChild(hint);

      // Measure & place cleanly beside the month's bar pair so neither bar nor card header is obscured
      var cRect = chart.getBoundingClientRect();
      var pairEl = trigger.closest(".bar-pair") || trigger;
      var pRect = pairEl.getBoundingClientRect();
      var tipW = tooltip.offsetWidth || 204;
      var tipH = tooltip.offsetHeight || 126;
      var pairLeft = pRect.left - cRect.left;
      var pairRight = pRect.right - cRect.left;
      var placeLeft = (pairLeft + pRect.width / 2) > (cRect.width * 0.52);
      var x = placeLeft ? (pairLeft - tipW - 12) : (pairRight + 12);
      x = Math.max(4, Math.min(cRect.width - tipW - 4, x));

      var fillEl = trigger.querySelector(".bar:not(.is-empty)");
      var anchorTop = fillEl ? (fillEl.getBoundingClientRect().top - cRect.top) : (pRect.height * 0.35);
      var y = Math.max(4, Math.min(cRect.height - tipH - 28, anchorTop - 10));

      tooltip.style.setProperty("--tip-x", x.toFixed(1) + "px");
      tooltip.style.setProperty("--tip-y", y.toFixed(1) + "px");
      tooltip.classList.add("is-visible");
      tooltip.setAttribute("aria-hidden", "false");
    }

    function hideTooltip() {
      activeTrigger = null;
      triggers.forEach(function (el) { el.classList.remove("is-active"); });
      tooltip.classList.remove("is-visible");
      tooltip.setAttribute("aria-hidden", "true");
    }

    triggers.forEach(function (trigger) {
      trigger.addEventListener("pointerenter", function (event) {
        if (event.pointerType === "touch") return;
        showTooltip(trigger);
      });
      trigger.addEventListener("focus", function () { showTooltip(trigger); });
      trigger.addEventListener("blur", function () {
        window.setTimeout(function () {
          if (!chart.contains(document.activeElement)) hideTooltip();
        }, 60);
      });
      // Touch phones: first tap reveals the Income/Expenses/Savings tooltip, second tap opens transactions
      trigger.addEventListener("click", function (event) {
        if (hasFinePointer()) return;
        if (activeTrigger !== trigger) {
          event.preventDefault();
          showTooltip(trigger);
        }
      });
    });

    chart.addEventListener("pointerleave", hideTooltip);
    document.addEventListener("click", function (event) {
      if (activeTrigger && !chart.contains(event.target)) hideTooltip();
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && activeTrigger) hideTooltip();
    });
  });

  // =========================================================================
  // Existing progressive enhancements
  // =========================================================================

  // --- Mobile navigation ----------------------------------------------------
  var openNav = document.querySelector("[data-nav-open]");
  if (openNav) {
    var sidebar = document.getElementById(openNav.getAttribute("aria-controls"));
    var dismissNav = sidebar.querySelector("[data-nav-dismiss]");
    var mobileNav = window.matchMedia("(max-width: 900px)");
    var mainPane = document.querySelector(".main");

    function setNav(open, returnFocus) {
      document.body.classList.toggle("nav-open", open);
      openNav.setAttribute("aria-expanded", String(open));
      sidebar.inert = mobileNav.matches && !open;
      mainPane.inert = open;
      if (open) {
        sidebar.setAttribute("role", "dialog");
        sidebar.setAttribute("aria-modal", "true");
        dismissNav.focus();
      } else {
        sidebar.removeAttribute("role");
        sidebar.removeAttribute("aria-modal");
        if (returnFocus) openNav.focus();
      }
    }
    openNav.addEventListener("click", function () { setNav(true, false); });
    [dismissNav, document.querySelector("[data-nav-close]")].forEach(function (control) {
      control.addEventListener("click", function () { setNav(false, true); });
    });
    sidebar.addEventListener("keydown", function (event) {
      if (!document.body.classList.contains("nav-open")) return;
      if (event.key === "Escape") { setNav(false, true); return; }
      if (event.key !== "Tab") return;
      var items = sidebar.querySelectorAll("a[href], button:not(:disabled)");
      var first = items[0], last = items[items.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault(); last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault(); first.focus();
      }
    });
    mobileNav.addEventListener("change", function () { setNav(false, false); });
    setNav(false, false);
  }
  // --- Toast messages: auto-dismiss after a few seconds -----------------------
  function dismiss(toast) {
    if (!toast || toast.classList.contains("is-leaving")) return;
    toast.classList.add("is-leaving");
    setTimeout(function () { toast.remove(); }, 260);
  }
  document.querySelectorAll("[data-toast]").forEach(function (toast, index) {
    var isImportant = toast.classList.contains("toast-error") || toast.classList.contains("toast-warning");
    var timer = setTimeout(function () { dismiss(toast); }, (isImportant ? 9000 : 4500) + index * 400);
    toast.addEventListener("mouseenter", function () { clearTimeout(timer); });
    toast.querySelector("[data-toast-close]").addEventListener("click", function () { dismiss(toast); });
  });

  // --- Category icon picker live preview & colour sync ---------------------
  document.querySelectorAll("[data-icon-picker]").forEach(function (picker) {
    var preview = picker.querySelector("[data-icon-preview]");
    var previewLabel = picker.querySelector("[data-icon-preview-label]");
    var radios = picker.querySelectorAll("input[type='radio'][name='icon']");
    var form = picker.closest("form");
    var colorInput = form && form.querySelector("input[name='color']");

    function syncPreview() {
      var checked = picker.querySelector("input[type='radio'][name='icon']:checked");
      if (!checked) return;
      var option = checked.closest(".icon-picker-option");
      var svg = option && option.querySelector("svg");
      if (preview && svg) {
        preview.innerHTML = "";
        var clone = svg.cloneNode(true);
        clone.setAttribute("width", "20");
        clone.setAttribute("height", "20");
        preview.appendChild(clone);
      }
      if (previewLabel && option) {
        previewLabel.textContent = option.getAttribute("title") || checked.value;
      }
    }

    function syncColor() {
      if (!colorInput || !colorInput.value) return;
      picker.style.setProperty("--picker-color", colorInput.value);
      if (preview) preview.style.setProperty("--c", colorInput.value);
    }

    radios.forEach(function (radio) {
      radio.addEventListener("change", function () {
        syncPreview();
        var tile = radio.nextElementSibling;
        if (tile) triggerControlSquash(tile);
      });
    });
    if (colorInput) {
      colorInput.addEventListener("input", syncColor);
      colorInput.addEventListener("change", syncColor);
      syncColor();
    }
    syncPreview();
  });

  // --- Searchable currency selects (with origin-aware menu reveal) ---------
  document.querySelectorAll("select[data-searchable-select]").forEach(function (select) {
    var wrapper = document.createElement("div");
    wrapper.className = "searchable-select";
    select.parentNode.insertBefore(wrapper, select);
    wrapper.appendChild(select);

    var input = document.createElement("input");
    input.type = "text";
    input.className = select.className;
    input.id = select.id + "-search";
    input.autocomplete = "off";
    input.placeholder = t("currencyPlaceholder");
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-autocomplete", "list");
    ["aria-describedby", "aria-invalid"].forEach(function (attribute) {
      if (select.hasAttribute(attribute)) input.setAttribute(attribute, select.getAttribute(attribute));
    });
    if (errorSummary) {
      errorSummary.querySelectorAll("a").forEach(function (link) {
        if (link.hash === "#" + select.id) link.hash = input.id;
      });
    }
    input.setAttribute("aria-expanded", "false");

    var label = Array.prototype.find.call(
      document.querySelectorAll("label[for]"),
      function (item) { return item.htmlFor === select.id; }
    );
    if (label) {
      if (!label.id) label.id = select.id + "-label";
      input.setAttribute("aria-labelledby", label.id);
      label.htmlFor = input.id;
    }

    var list = document.createElement("div");
    list.className = "searchable-select-options";
    list.id = select.id + "-options";
    list.setAttribute("role", "listbox");
    list.hidden = true;
    input.setAttribute("aria-controls", list.id);

    wrapper.appendChild(input);
    wrapper.appendChild(list);
    select.classList.add("searchable-select-native");
    select.tabIndex = -1;
    select.setAttribute("aria-hidden", "true");

    var activeIndex = -1;
    var matches = [];
    var syncing = false;
    var hasBlankOption = Array.prototype.some.call(select.options, function (option) { return !option.value; });

    function selectedOption() {
      return select.options[select.selectedIndex];
    }

    function closeList() {
      list.hidden = true;
      list.classList.remove("is-origin-open");
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
      activeIndex = -1;
    }

    function choose(option) {
      select.value = option.value;
      input.value = option.textContent;
      input.setCustomValidity("");
      select.dispatchEvent(new Event("change", { bubbles: true }));
      closeList();
    }

    function setActive(index) {
      if (!matches.length) return;
      activeIndex = Math.max(0, Math.min(index, matches.length - 1));
      Array.prototype.forEach.call(list.children, function (item, itemIndex) {
        var active = itemIndex === activeIndex;
        item.classList.toggle("is-active", active);
        item.setAttribute("aria-selected", active ? "true" : "false");
      });
      var activeOption = list.children[activeIndex];
      if (activeOption) {
        input.setAttribute("aria-activedescendant", activeOption.id);
        activeOption.scrollIntoView({ block: "nearest" });
      }
    }

    function renderOptions(query) {
      var term = query.trim().toLocaleLowerCase();
      matches = Array.prototype.filter.call(select.options, function (option) {
        return option.value && option.textContent.toLocaleLowerCase().indexOf(term) !== -1;
      });
      list.textContent = "";
      activeIndex = -1;

      if (!matches.length) {
        var empty = document.createElement("div");
        empty.className = "searchable-select-empty";
        empty.textContent = t("noCurrencies");
        list.appendChild(empty);
        return;
      }

      matches.forEach(function (option, index) {
        var item = document.createElement("div");
        item.className = "searchable-select-option";
        item.id = list.id + "-" + index;
        item.textContent = option.textContent;
        item.setAttribute("role", "option");
        item.setAttribute("aria-selected", "false");
        item.addEventListener("mousedown", function (event) { event.preventDefault(); });
        item.addEventListener("click", function () { choose(option); });
        list.appendChild(item);
      });
    }

    function openList(query) {
      var wasHidden = list.hidden;
      renderOptions(query);
      list.hidden = false;
      if (wasHidden) {
        setMenuOrigin(list, input);
        list.classList.remove("is-origin-open");
        void list.offsetWidth;
        list.classList.add("is-origin-open");
      }
      input.setAttribute("aria-expanded", "true");
    }

    var initial = selectedOption();
    input.value = initial && initial.value ? initial.textContent : "";
    input.addEventListener("focus", function () {
      input.select();
      openList("");
    });
    // Update the hidden <select> without rewriting what the user is typing.
    function setValueQuietly(value) {
      if (select.value === value) return;
      syncing = true;
      select.value = value;
      select.dispatchEvent(new Event("change", { bubbles: true }));
      syncing = false;
    }

    input.addEventListener("input", function () {
      var query = input.value.trim().toLocaleLowerCase();
      var exact = Array.prototype.find.call(select.options, function (option) {
        return option.value && (
          option.value.toLocaleLowerCase() === query ||
          option.textContent.toLocaleLowerCase() === query
        );
      });
      // An exact match (e.g. "aed") is remembered, but the text is left alone
      // so Backspace keeps working; the full name is filled in on blur.
      if (exact) {
        setValueQuietly(exact.value);
        input.setCustomValidity("");
      } else if (!query && hasBlankOption) {
        setValueQuietly("");
        input.setCustomValidity("");
      } else {
        input.setCustomValidity(t("chooseCurrency"));
      }
      openList(input.value);
    });
    input.addEventListener("keydown", function (event) {
      if (event.key === "ArrowDown") {
        event.preventDefault();
        if (list.hidden) openList(input.value);
        setActive(activeIndex + 1);
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        setActive(activeIndex < 0 ? matches.length - 1 : activeIndex - 1);
      } else if (event.key === "Enter" && !list.hidden) {
        if (activeIndex >= 0 && matches[activeIndex]) {
          event.preventDefault();
          choose(matches[activeIndex]);
        }
      } else if (event.key === "Escape") {
        closeList();
        var current = selectedOption();
        input.value = current && current.value ? current.textContent : "";
        input.setCustomValidity("");
      }
    });
    input.addEventListener("blur", function () {
      window.setTimeout(function () {
        closeList();
        if (!input.validationMessage) {
          var current = selectedOption();
          input.value = current && current.value ? current.textContent : "";
        }
      }, 120);
    });
    select.addEventListener("change", function () {
      if (syncing) return;
      var current = selectedOption();
      input.value = current && current.value ? current.textContent : "";
      input.setCustomValidity("");
    });
  });

  // Keep numeric inputs aligned with the precision of the selected currency.
  function applyCurrencyPrecision(field, option, positiveOnly) {
    if (!field || !option) return;
    var places = parseInt(option.getAttribute("data-decimal-places") || "2", 10);
    var step = places === 0 ? "1" : "0." + "0".repeat(places - 1) + "1";
    field.step = step;
    field.placeholder = places === 0 ? "0" : "0." + "0".repeat(places);
    if (positiveOnly) field.min = step;
  }

  document.querySelectorAll("select[data-searchable-select]").forEach(function (select) {
    var form = select.closest("form");
    if (!form) return;
    function updateAmounts() {
      var option = select.options[select.selectedIndex];
      ["opening_balance", "credit_limit", "limit", "amount"].forEach(function (name) {
        applyCurrencyPrecision(
          form.elements.namedItem(name),
          option,
          name === "limit" || name === "amount"
        );
      });
    }
    select.addEventListener("change", updateAmounts);
    updateAmounts();
  });

  // --- Transaction form: categories by type + live currency conversion skeleton handoff
  var form = document.querySelector("[data-transaction-form]");
  if (form) {
    var category = form.querySelector("select[name='category']");
    var radios = form.querySelectorAll("input[name='kind']");
    var accountSelect = form.querySelector("select[name='account']");
    var currencySelect = form.querySelector("select[name='currency']");
    var amountInput = form.querySelector("input[name='amount']");
    var previewEl = form.querySelector("[data-conversion-preview]");
    var exchangeUrl = form.getAttribute("data-exchange-rate-url");
    var currencyPinned = false;
    var previewTimer = null;
    var previewSeq = 0;

    function currentKind() {
      var checked = form.querySelector("input[name='kind']:checked");
      return checked ? checked.value : null;
    }

    function filterCategories() {
      var kind = currentKind();
      if (!category || !kind) return;
      Array.prototype.forEach.call(category.options, function (option) {
        var optionKind = option.getAttribute("data-kind");
        var visible = !optionKind || optionKind === kind;
        option.hidden = !visible;
        option.disabled = !visible;
      });
      var selected = category.options[category.selectedIndex];
      if (selected && selected.disabled) category.value = "";
    }

    function selectedAccountOption() {
      return accountSelect && accountSelect.options[accountSelect.selectedIndex];
    }

    function updateConversionPreview() {
      if (!previewEl || !exchangeUrl || !accountSelect || !currencySelect) return;
      var accOpt = selectedAccountOption();
      var toCurrency = accOpt ? accOpt.getAttribute("data-currency") : "";
      var accName = accOpt ? accOpt.getAttribute("data-account-name") : "";
      var fromCurrency = currencySelect.value;

      if (!fromCurrency || !toCurrency || fromCurrency === toCurrency) {
        previewEl.hidden = true;
        previewEl.classList.remove("is-skeleton", "is-handoff-in");
        previewEl.textContent = "";
        return;
      }

      var rawAmount = amountInput ? amountInput.value.trim() : "";
      var parsed = parseFloat(rawAmount);
      var query = "?from=" + encodeURIComponent(fromCurrency) + "&to=" + encodeURIComponent(toCurrency);
      if (rawAmount && !isNaN(parsed) && parsed > 0) {
        query += "&amount=" + encodeURIComponent(rawAmount);
      }

      clearTimeout(previewTimer);
      var seq = ++previewSeq;
      // Show sleek shimmer skeleton while exchange rate loads
      if (!prefersReducedMotion()) {
        previewEl.hidden = false;
        previewEl.classList.remove("is-handoff-in");
        previewEl.classList.add("is-skeleton");
        if (!previewEl.textContent) previewEl.textContent = "\u00a0";
      }

      previewTimer = setTimeout(function () {
        fetch(exchangeUrl + query, { headers: { Accept: "application/json" } })
          .then(function (resp) { return resp.ok ? resp.json() : null; })
          .then(function (data) {
            if (seq !== previewSeq || !data || data.same_currency) return;
            var params = {
              amount: data.formatted_converted, account: accName,
              from: data.from, to: data.to, rate: data.rate
            };
            var key = data.formatted_converted ? "convertsTo" : "willConvert";
            previewEl.classList.remove("is-skeleton");
            previewEl.textContent = t(accName ? key + "Account" : key, params);
            previewEl.hidden = false;
            previewEl.classList.remove("is-handoff-in");
            void previewEl.offsetWidth;
            previewEl.classList.add("is-handoff-in");
          })
          .catch(function () {
            previewEl.classList.remove("is-skeleton");
            if (previewEl.textContent === "\u00a0") previewEl.hidden = true;
          });
      }, 150);
    }

    if (currencySelect && accountSelect) {
      var initialAcc = selectedAccountOption();
      if (initialAcc && currencySelect.value && currencySelect.value !== initialAcc.getAttribute("data-currency")) {
        currencyPinned = true;
      }
      currencySelect.addEventListener("change", function (event) {
        if (!event.detail || !event.detail.fromAccountSync) {
          currencyPinned = true;
        }
        updateConversionPreview();
      });
      accountSelect.addEventListener("change", function () {
        var accOpt = selectedAccountOption();
        var accCurrency = accOpt ? accOpt.getAttribute("data-currency") : "";
        if (accCurrency && !currencyPinned && currencySelect.value !== accCurrency) {
          currencySelect.value = accCurrency;
          currencySelect.dispatchEvent(new CustomEvent("change", { bubbles: true, detail: { fromAccountSync: true } }));
        }
        updateConversionPreview();
      });
      if (amountInput) {
        amountInput.addEventListener("input", updateConversionPreview);
      }
      updateConversionPreview();
    }

    radios.forEach(function (radio) { radio.addEventListener("change", filterCategories); });
    filterCategories();
  }
})();
