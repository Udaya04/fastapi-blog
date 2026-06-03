
// Error message extraction from API reponses

export function extractErrorMessage(error) {
    if (typeof error.detail === "string") {
        return error.detail;
    }
        else if (Array.isArray(error.detail)) {
        return error.detail.map((err) => {
            if (typeof err.msg === "string") {
                return err.msg;
            } else {
                return "An unknown error occurred.";
            }
        }).join(" ");
    } else if (error.detail && typeof error.detail.msg === "string") {
        return error.detail.msg;
    }
    return "An unknown error occurred.Please try again.";
}

export const getErrorMessage = extractErrorMessage;


// show a Bootrap  Modalby id
export function showModal(modalId) {
    const modal=bootstrap.Modal.getOrCreateInstance(document.getElementById(modalId));
    modal.show();
    return modal;
}


// hide a Bootstrap modal by id
export function hideModal(modalId) {
    const modal=bootstrap.Modal.getOrCreateInstance(document.getElementById(modalId));
    if (modal) {
        modal.hide();
    }
}

// set the current year in the footer
export function setCurrentYear() {
    const yearSpan=document.getElementById("year");
    if (yearSpan) {
        yearSpan.textContent=new Date().getFullYear();
    }
}



// XSS prevention for dynamic content insertion
export function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

// Date formatting to match server's strftime("%B %d, %Y")
export function formatDate(dateString) {
  const date = new Date(dateString);
  return date.toLocaleDateString("en-US", {
    year: "numeric",
    month: "long",
    day: "2-digit",
  });
}


