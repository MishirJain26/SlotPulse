(() => {
  "use strict";

  const THEME_KEY = "slotpulse-theme";
  const RESOURCE_ID_REGEX = /^RES-[A-Z0-9-]{2,16}$/;
  const DATE_REGEX = /^\d{4}-\d{2}-\d{2}$/;
  const BACKUP_CODE_REGEX = /^[A-Za-z0-9]{8}$/;

  function applyTheme(theme) {
    const isDark = theme === "dark";
    document.body.classList.toggle("dark-mode", isDark);
    document.documentElement.setAttribute("data-bs-theme", isDark ? "dark" : "light");
    const btn = document.getElementById("themeToggleBtn");
    if (btn) {
      btn.textContent = isDark ? "Light Mode" : "Dark Mode";
    }
  }

  function toggleTheme() {
    const next = document.body.classList.contains("dark-mode") ? "light" : "dark";
    localStorage.setItem(THEME_KEY, next);
    applyTheme(next);
  }

  // Expose globally so inline onclick="toggleTheme()" in base.html also works
  window.toggleTheme = toggleTheme;

  function showAlert(message, type = "info") {
    const box = document.getElementById("bookingAlertBox");
    if (!box) return;
    box.className = `alert alert-${type}`;
    box.textContent = message;
  }

  function validateBookingInputs({ resource_id, slot_date, slot_hour, purpose }) {
    if (!RESOURCE_ID_REGEX.test(resource_id)) {
      return "Resource ID must look like RES-LAB03.";
    }
    if (!DATE_REGEX.test(slot_date)) {
      return "Date must use YYYY-MM-DD format.";
    }
    const hourNum = Number(slot_hour);
    if (!Number.isInteger(hourNum) || hourNum < 8 || hourNum > 19) {
      return "Slot hour must be an integer between 8 and 19 (08:00–20:00).";
    }
    if (!purpose || !purpose.trim()) {
      return "Please select a study purpose.";
    }
    return null;
  }

  function showModalById(id) {
    const modalEl = document.getElementById(id);
    if (!modalEl || typeof bootstrap === "undefined") return;
    bootstrap.Modal.getOrCreateInstance(modalEl).show();
  }

  function hideModalById(id) {
    const modalEl = document.getElementById(id);
    if (!modalEl || typeof bootstrap === "undefined") return;
    const instance = bootstrap.Modal.getInstance(modalEl);
    if (instance) instance.hide();
  }

  function openBookRecommendModal(bookingId, purpose = "study") {
    const idInput = document.getElementById("bookModalBookingId");
    const purposeInput = document.getElementById("bookModalPurpose");
    if (idInput) idInput.value = bookingId || "";
    if (purposeInput) purposeInput.value = purpose || "study";
    showModalById("bookRecommendModal");
    loadBookRecommendations();
  }

  function buildBookCard(book, bookingId) {
    const col = document.createElement("div");
    col.className = "col-md-4";

    const card = document.createElement("div");
    card.className = "card h-100 shadow-sm border";

    const body = document.createElement("div");
    body.className = "card-body d-flex flex-column";

    const title = document.createElement("h6");
    title.className = "card-title mb-1";
    title.textContent = book.title || "Untitled Book";

    const author = document.createElement("p");
    author.className = "card-subtitle text-muted small mb-2";
    author.textContent = book.author || "Reference Text";

    const availBadge = document.createElement("span");
    availBadge.className = "badge bg-success-subtle text-success-emphasis border border-success-subtle mb-2 align-self-start";
    const avail = Number(book.available_copies ?? 0);
    const total = Number(book.total_copies ?? avail);
    availBadge.textContent = `Available: ${avail} of ${total} copies`;

    const reason = document.createElement("p");
    reason.className = "small text-muted flex-grow-1 mb-3";
    reason.textContent = book.reason || `Matches ${book.subject || "your course"} study needs.`;

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn btn-sm btn-success mt-auto";
    btn.textContent = avail > 0 ? "Assign Book to Slot" : "Out of Stock";
    btn.disabled = avail <= 0 || !bookingId;
    btn.dataset.assignBook = "true";
    btn.dataset.bookId = book._id || "";
    btn.dataset.bookingId = bookingId || "";

    body.append(title, author, availBadge, reason, btn);
    card.appendChild(body);
    col.appendChild(card);
    return col;
  }

  async function loadBookRecommendations() {
    const cardsContainer = document.getElementById("bookRecCards");
    const statusEl = document.getElementById("bookRecStatus");
    const modeBadge = document.getElementById("bookRecModeBadge");
    if (!cardsContainer) return;

    const bookingId = document.getElementById("bookModalBookingId")?.value || "";
    const purpose = document.getElementById("bookModalPurpose")?.value || "study";
    const subject = document.getElementById("bookSubjectSelect")?.value || "";
    const query = document.getElementById("bookTopicInput")?.value.trim() || "";

    cardsContainer.textContent = "";
    if (statusEl) statusEl.textContent = "Loading recommendations...";

    try {
      const params = new URLSearchParams({ subject, purpose, q: query });
      const res = await fetch(`/api/books/recommend?${params.toString()}`);
      const data = await res.json();
      if (!res.ok) {
        if (statusEl) statusEl.textContent = data.error || "Could not load recommendations.";
        return;
      }

      if (modeBadge) {
        const isAi = data.mode === "ai";
        modeBadge.className = isAi ? "badge bg-info text-dark" : "badge bg-secondary";
        modeBadge.textContent = isAi ? "AI Pick" : "Smart Local";
      }

      const recs = Array.isArray(data.recommendations) ? data.recommendations : [];
      if (recs.length === 0) {
        if (statusEl) statusEl.textContent = "No available reference books found right now.";
        return;
      }

      if (statusEl) statusEl.textContent = "";
      recs.forEach((book) => {
        cardsContainer.appendChild(buildBookCard(book, bookingId));
      });
    } catch {
      if (statusEl) statusEl.textContent = "Network error while fetching recommendations.";
    }
  }

  async function handleAssignBook(bookingId, bookId, buttonEl) {
    buttonEl.disabled = true;
    try {
      const res = await fetch(`/api/bookings/${encodeURIComponent(bookingId)}/book`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ book_id: bookId }),
      });
      const data = await res.json();
      if (!res.ok) {
        showAlert(data.error || "Could not assign book.", "danger");
        buttonEl.disabled = false;
        return;
      }

      const titleSpan = document.getElementById(`bookTitle-${bookingId}`);
      if (titleSpan) {
        titleSpan.textContent = data.assigned_book_title || "Assigned";
      }
      const cell = document.getElementById(`bookCell-${bookingId}`);
      if (cell) {
        const openBtn = cell.querySelector("[data-open-book-modal]");
        if (openBtn) openBtn.textContent = "Change Book";
        if (!cell.querySelector("[data-remove-book]")) {
          const removeBtn = document.createElement("button");
          removeBtn.type = "button";
          removeBtn.className = "btn btn-outline-danger btn-sm py-0 px-2";
          removeBtn.dataset.removeBook = "true";
          removeBtn.dataset.bookingId = bookingId;
          removeBtn.textContent = "Remove";
          cell.firstElementChild?.appendChild(removeBtn);
        }
      }

      hideModalById("bookRecommendModal");
      showAlert(`Assigned "${data.assigned_book_title}" to booking ${bookingId}.`, "success");
    } catch {
      showAlert("Network error while assigning book.", "danger");
      buttonEl.disabled = false;
    }
  }

  async function handleRemoveBook(bookingId, buttonEl) {
    buttonEl.disabled = true;
    try {
      const res = await fetch(`/api/bookings/${encodeURIComponent(bookingId)}/book`, {
        method: "DELETE",
      });
      const data = await res.json();
      if (!res.ok) {
        showAlert(data.error || "Could not remove book.", "danger");
        buttonEl.disabled = false;
        return;
      }

      const titleSpan = document.getElementById(`bookTitle-${bookingId}`);
      if (titleSpan) titleSpan.textContent = "None";
      const cell = document.getElementById(`bookCell-${bookingId}`);
      const openBtn = cell?.querySelector("[data-open-book-modal]");
      if (openBtn) openBtn.textContent = "Add Book";
      buttonEl.remove();

      showAlert(`Reference book removed from booking ${bookingId}.`, "info");
    } catch {
      showAlert("Network error while removing book.", "danger");
      buttonEl.disabled = false;
    }
  }

  async function handleCancelBooking(bookingId, buttonEl) {
    const confirmed = window.confirm(
      "Cancel this booking? Cancelling within 30 minutes of start counts as a LATE_CANCEL."
    );
    if (!confirmed) return;

    buttonEl.disabled = true;
    try {
      const res = await fetch(`/api/bookings/${encodeURIComponent(bookingId)}/cancel`, {
        method: "POST",
      });
      const data = await res.json();
      if (!res.ok) {
        showAlert(data.error || "Could not cancel booking.", "danger");
        buttonEl.disabled = false;
        return;
      }

      const badge = document.getElementById(`statusBadge-${bookingId}`);
      if (badge) {
        const isLate = data.status === "LATE_CANCEL";
        badge.className = isLate ? "badge bg-warning text-dark" : "badge bg-secondary";
        badge.textContent = data.status;
      }

      const row = document.querySelector(`[data-booking-row="${bookingId}"]`);
      if (row) {
        row.querySelectorAll("[data-view-qr], [data-cancel-booking], [data-open-book-modal], [data-remove-book]").forEach((el) => {
          el.disabled = true;
        });
      }

      if (data.released_book?.released) {
        const titleSpan = document.getElementById(`bookTitle-${bookingId}`);
        if (titleSpan) titleSpan.textContent = "None (released)";
      }

      let msg = `Booking ${bookingId} marked as ${data.status}.`;
      if (data.promoted?.user_id) {
        msg += ` Waitlisted user ${data.promoted.user_id} was promoted (score ${data.promoted.score}).`;
      }
      showAlert(msg, data.status === "LATE_CANCEL" ? "warning" : "success");
    } catch {
      showAlert("Network error while cancelling booking.", "danger");
      buttonEl.disabled = false;
    }
  }

  function openQrPassModal(btn) {
    const resourceId = btn.dataset.resourceId || "";
    const slotLabel = btn.dataset.slotLabel || "";
    const qrToken = btn.dataset.qrToken || "";
    const backupCode = btn.dataset.backupCode || "";

    const resEl = document.getElementById("qrResourceLabel");
    const slotEl = document.getElementById("qrSlotLabel");
    const codeEl = document.getElementById("qrBackupCode");
    const tokEl = document.getElementById("qrTokenText");
    const container = document.getElementById("qrCodeContainer");

    if (resEl) resEl.textContent = resourceId;
    if (slotEl) slotEl.textContent = slotLabel;
    if (codeEl) {
      codeEl.textContent = BACKUP_CODE_REGEX.test(backupCode) ? backupCode : (backupCode || "N/A");
    }
    if (tokEl) tokEl.textContent = qrToken || "Unavailable";

    if (container) {
      container.textContent = "";
      if (typeof QRCode !== "undefined" && qrToken) {
        new QRCode(container, {
          text: qrToken,
          width: 192,
          height: 192,
          colorDark: "#0F766E",
          colorLight: "#FFFFFF",
          correctLevel: QRCode.CorrectLevel.M,
        });
      } else {
        const fallback = document.createElement("p");
        fallback.className = "small text-muted mb-0 px-2";
        fallback.textContent = "QR renderer unavailable offline. Use the 8-character backup code below.";
        container.appendChild(fallback);
      }
    }

    showModalById("qrPassModal");
  }

  async function handleBookingSubmit(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const payload = {
      resource_id: (form.querySelector("[name='resource_id']")?.value || "").trim().toUpperCase(),
      slot_date: (form.querySelector("[name='slot_date']")?.value || "").trim(),
      slot_hour: Number(form.querySelector("[name='slot_hour']")?.value),
      purpose: (form.querySelector("[name='purpose']")?.value || "").trim().toLowerCase(),
    };

    const validationError = validateBookingInputs(payload);
    if (validationError) {
      showAlert(validationError, "warning");
      return;
    }

    try {
      const res = await fetch("/api/bookings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();

      if (res.status === 201) {
        const newId = data._id || data.booking_id;
        showAlert(`Slot confirmed! Booking ID: ${newId}`, "success");
        openBookRecommendModal(newId, payload.purpose);
        return;
      }

      showAlert(data.error || "Booking could not be completed.", res.status === 409 ? "warning" : "danger");
    } catch {
      showAlert("Network error while creating booking.", "danger");
    }
  }

  async function handleJoinWaitlist(btn) {
    const payload = {
      resource_id: (btn.dataset.resourceId || "").trim().toUpperCase(),
      slot_date: (btn.dataset.slotDate || "").trim(),
      slot_hour: Number(btn.dataset.slotHour),
      purpose: (btn.dataset.purpose || "study").trim().toLowerCase(),
    };
    const err = validateBookingInputs(payload);
    if (err) {
      showAlert(err, "warning");
      return;
    }

    btn.disabled = true;
    try {
      const res = await fetch("/api/waitlist", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (res.ok) {
        showAlert("Added to waitlist! You will be promoted automatically if this slot opens.", "success");
      } else {
        showAlert(data.error || "Could not join waitlist.", "warning");
        btn.disabled = false;
      }
    } catch {
      showAlert("Network error while joining waitlist.", "danger");
      btn.disabled = false;
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    const savedTheme = localStorage.getItem(THEME_KEY) || "light";
    applyTheme(savedTheme);

    const bookingForm = document.getElementById("bookingForm");
    if (bookingForm) {
      bookingForm.addEventListener("submit", handleBookingSubmit);
    }

    const findBooksBtn = document.getElementById("findBooksBtn");
    if (findBooksBtn) {
      findBooksBtn.addEventListener("click", loadBookRecommendations);
    }

    // Event delegation keeps dynamically updated buttons working cleanly
    document.addEventListener("click", (event) => {
      const qrBtn = event.target.closest("[data-view-qr]");
      if (qrBtn) {
        openQrPassModal(qrBtn);
        return;
      }

      const cancelBtn = event.target.closest("[data-cancel-booking]");
      if (cancelBtn) {
        handleCancelBooking(cancelBtn.dataset.bookingId, cancelBtn);
        return;
      }

      const openBookBtn = event.target.closest("[data-open-book-modal]");
      if (openBookBtn) {
        openBookRecommendModal(openBookBtn.dataset.bookingId, openBookBtn.dataset.purpose);
        return;
      }

      const assignBtn = event.target.closest("[data-assign-book]");
      if (assignBtn) {
        handleAssignBook(assignBtn.dataset.bookingId, assignBtn.dataset.bookId, assignBtn);
        return;
      }

      const removeBookBtn = event.target.closest("[data-remove-book]");
      if (removeBookBtn) {
        handleRemoveBook(removeBookBtn.dataset.bookingId, removeBookBtn);
        return;
      }

      const waitlistBtn = event.target.closest("[data-join-waitlist]");
      if (waitlistBtn) {
        handleJoinWaitlist(waitlistBtn);
      }
    });
  });
})();