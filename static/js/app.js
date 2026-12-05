// Small progressive enhancements. Every page works without JavaScript.
(function () {
  "use strict";

  var errorSummary = document.querySelector("[data-error-summary]");
  if (errorSummary) errorSummary.focus();

  // --- Theme toggle (light / dark) ---------------------------------------
  document.querySelectorAll("[data-theme-toggle]").forEach(function (button) {
    button.addEventListener("click", function () {
      var root = document.documentElement;
      var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      try { localStorage.setItem("bw-theme", next); } catch (e) { /* storage blocked */ }
    });
  });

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
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") {
      document.querySelectorAll("[data-dropdown].is-open").forEach(function (d) { d.classList.remove("is-open"); });
    }
  });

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

  // --- Dropdown menus ---------------------------------------------------------
  document.querySelectorAll("[data-dropdown]").forEach(function (dropdown) {
    var toggle = dropdown.querySelector("[data-dropdown-toggle]");
    toggle.addEventListener("click", function (e) {
      e.stopPropagation();
      var open = dropdown.classList.toggle("is-open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
  });
  document.addEventListener("click", function () {
    document.querySelectorAll("[data-dropdown].is-open").forEach(function (d) { d.classList.remove("is-open"); });
  });

  // --- Collapsible filter panel -------------------------------------------------
  document.querySelectorAll("[data-collapse-toggle]").forEach(function (button) {
    var panel = document.getElementById(button.getAttribute("data-collapse-toggle"));
    if (!panel) return;
    button.addEventListener("click", function () {
      var open = panel.classList.toggle("is-open");
      button.setAttribute("aria-expanded", open ? "true" : "false");
    });
  });

  // --- Category emoji picker; the icon field remains editable ---------------
  var categoryEmojis = [
    ["🍎", "Food"], ["🛒", "Groceries"], ["🍽️", "Dining"], ["☕", "Coffee"],
    ["🏠", "Home"], ["💡", "Utilities"], ["🧹", "Household"], ["🚗", "Car"],
    ["🚌", "Transit"], ["🚆", "Train"], ["✈️", "Travel"], ["🏖️", "Vacation"],
    ["🛍️", "Shopping"], ["👕", "Clothing"], ["🎁", "Gifts"], ["💊", "Medicine"],
    ["🏥", "Health"], ["🏋️", "Fitness"], ["⚽", "Sports"], ["🐶", "Pets"],
    ["🐱", "Pets"], ["🎓", "Education"], ["📚", "Books"], ["🎮", "Games"],
    ["🎬", "Movies"], ["🎵", "Music"], ["📱", "Phone"], ["💻", "Technology"],
    ["💰", "Savings"], ["💵", "Income"], ["💳", "Card"], ["🏦", "Bank"],
    ["💼", "Work"], ["📈", "Investment"], ["📦", "Package"], ["🧾", "Bills"],
    ["🌱", "Garden"], ["🌍", "Environment"], ["💎", "Luxury"], ["🔧", "Repairs"],
    ["🏷️", "Tag"], ["🎉", "Celebration"], ["🍔", "Fast food"], ["🥦", "Produce"]
  ];

  document.querySelectorAll("[data-emoji-picker]").forEach(function (picker) {
    var input = picker.querySelector("input[name='icon']");
    var toggle = picker.querySelector("[data-emoji-picker-toggle]");
    var options = picker.querySelector(".emoji-picker-options");
    if (!input || !toggle || !options) return;

    toggle.hidden = false;
    categoryEmojis.forEach(function (choice) {
      var option = document.createElement("button");
      option.type = "button";
      option.className = "emoji-picker-option";
      option.textContent = choice[0];
      option.title = choice[1];
      option.setAttribute("aria-label", choice[1] + " emoji " + choice[0]);
      option.addEventListener("click", function () {
        input.value = choice[0];
        input.dispatchEvent(new Event("input", { bubbles: true }));
        options.hidden = true;
        toggle.setAttribute("aria-expanded", "false");
        input.focus();
      });
      options.appendChild(option);
    });

    toggle.addEventListener("click", function () {
      var isOpen = options.hidden;
      options.hidden = !isOpen;
      toggle.setAttribute("aria-expanded", isOpen ? "true" : "false");
    });
    document.addEventListener("click", function (event) {
      if (!picker.contains(event.target)) {
        options.hidden = true;
        toggle.setAttribute("aria-expanded", "false");
      }
    });
    picker.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && !options.hidden) {
        options.hidden = true;
        toggle.setAttribute("aria-expanded", "false");
        toggle.focus();
      }
    });
  });

  // --- Searchable currency selects ----------------------------------------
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
    input.placeholder = "Type a currency code or name";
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

    function selectedOption() {
      return select.options[select.selectedIndex];
    }

    function closeList() {
      list.hidden = true;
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
        empty.textContent = "No matching currencies";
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
      renderOptions(query);
      list.hidden = false;
      input.setAttribute("aria-expanded", "true");
    }

    var initial = selectedOption();
    input.value = initial && initial.value ? initial.textContent : "";
    input.addEventListener("focus", function () {
      input.select();
      openList("");
    });
    input.addEventListener("input", function () {
      var query = input.value.trim().toLocaleLowerCase();
      var exact = Array.prototype.find.call(select.options, function (option) {
        return option.value && (
          option.value.toLocaleLowerCase() === query ||
          option.textContent.toLocaleLowerCase() === query
        );
      });
      if (exact) {
        choose(exact);
      } else {
        input.setCustomValidity("Choose a currency from the matching options.");
        openList(input.value);
      }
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
      window.setTimeout(closeList, 120);
    });
    select.addEventListener("change", function () {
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
      ["opening_balance", "credit_limit", "limit"].forEach(function (name) {
        applyCurrencyPrecision(form.elements.namedItem(name), option, name === "limit");
      });
    }
    select.addEventListener("change", updateAmounts);
    updateAmounts();
  });

  document.querySelectorAll("select[name='account']").forEach(function (select) {
    var form = select.closest("form");
    var amount = form && form.elements.namedItem("amount");
    function updateAmountPrecision() {
      applyCurrencyPrecision(amount, select.options[select.selectedIndex], true);
    }
    select.addEventListener("change", updateAmountPrecision);
    updateAmountPrecision();
  });

  // --- Transaction form: only show categories matching the chosen type ---------
  var form = document.querySelector("[data-transaction-form]");
  if (form) {
    var category = form.querySelector("select[name='category']");
    var radios = form.querySelectorAll("input[name='kind']");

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

    radios.forEach(function (radio) { radio.addEventListener("change", filterCategories); });
    filterCategories();
  }
})();
