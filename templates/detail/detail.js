const listingPhoto = document.querySelector("#listing-photo");
const listingPhotoImg = document.querySelector("#listing-photo-img");

async function loadListingPhoto() {
  const vin = listingPhoto?.dataset.vin;
  if (!listingPhoto || !listingPhotoImg || !vin) return;

  try {
    const response = await fetch(`/api/cars/${encodeURIComponent(vin)}`);
    if (!response.ok) return;
    const data = await response.json();
    const image = typeof data.image === "string" ? data.image.trim() : "";
    if (!image) return;
    listingPhotoImg.src = image;
    listingPhoto.hidden = false;
  } catch {
    listingPhoto.hidden = true;
  }
}

loadListingPhoto();

const generateBtn = document.querySelector("#generate-lowball-btn");
const modal = document.querySelector("#lowball-modal");
const closeBtn = document.querySelector("#close-modal-btn");
const copyBtn = document.querySelector("#copy-message-btn");
const messageEl = document.querySelector("#generated-message");
const errorEl = document.querySelector("#message-error");

if (generateBtn && modal && closeBtn && copyBtn && messageEl && errorEl) {
  let activeController = null;
  let copyResetTimer = null;
  let currentMessage = "";

  function resetCopyButton() {
    clearTimeout(copyResetTimer);
    copyResetTimer = null;
    copyBtn.textContent = "Copy";
    copyBtn.classList.remove("copied");
  }

  function setError(text) {
    errorEl.textContent = text;
    errorEl.hidden = !text;
  }

  async function copyToClipboard(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
      return;
    }
    const temp = document.createElement("textarea");
    temp.value = text;
    temp.setAttribute("readonly", "");
    temp.style.position = "fixed";
    temp.style.opacity = "0";
    document.body.appendChild(temp);
    temp.select();
    document.execCommand("copy");
    document.body.removeChild(temp);
  }

  async function generateLowballMessage() {
    const vin = generateBtn.dataset.vin;
    console.log("Generate lowball message button clicked", { vin });
    if (!vin) return;

    if (activeController) {
      activeController.abort();
    }
    activeController = new AbortController();

    currentMessage = "";
    resetCopyButton();
    setError("");
    copyBtn.disabled = true;
    generateBtn.disabled = true;
    messageEl.textContent = "Generating message...";
    messageEl.setAttribute("aria-busy", "true");

    if (!modal.open) {
      modal.showModal();
    }

    try {
      // throw new Error("test");
      const response = await fetch(
        `/api/cars/${encodeURIComponent(vin)}/seller-message`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({}),
          signal: activeController.signal,
        },
      );
      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        throw new Error(
          data.detail || "Unable to generate a message. Please try again.",
        );
      }

      const message =
        typeof data.message === "string" ? data.message.trim() : "";
      if (!message) {
        throw new Error("No message was returned. Please try again.");
      }

      currentMessage = message;
      messageEl.textContent = message;
      copyBtn.disabled = false;
    } catch (err) {
      if (err.name === "AbortError") return;
      messageEl.textContent = "";
      setError(
        err.message || "Unable to generate a message. Please try again.",
      );
    } finally {
      messageEl.setAttribute("aria-busy", "false");
      generateBtn.disabled = false;
      activeController = null;
    }
  }

  generateBtn.addEventListener("click", generateLowballMessage);

  copyBtn.addEventListener("click", async () => {
    if (!currentMessage) return;
    try {
      await copyToClipboard(currentMessage);
      resetCopyButton();
      copyBtn.textContent = "Copied!";
      copyBtn.classList.add("copied");
      copyResetTimer = setTimeout(resetCopyButton, 2000);
    } catch {
      setError("Could not copy message to clipboard.");
    }
  });

  closeBtn.addEventListener("click", () => modal.close());

  modal.addEventListener("click", (event) => {
    if (event.target === modal) {
      modal.close();
    }
  });

  modal.addEventListener("close", () => {
    if (activeController) {
      activeController.abort();
      activeController = null;
    }
    resetCopyButton();
    generateBtn.disabled = false;
  });
}
