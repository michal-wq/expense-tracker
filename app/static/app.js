const form = document.getElementById("expense-form");
const errorBox = document.getElementById("error");
const savedMessage = document.getElementById("saved");
const amountInput = document.getElementById("amount");
const categoryInput = document.getElementById("category");
const dateInput = document.getElementById("date");
const submitButton = form.querySelector('button[type="submit"]');

for (const input of [amountInput, categoryInput]) {
  input.addEventListener("input", () => input.setCustomValidity(""));
}

// Today in the local time zone; toISOString() alone would give the UTC date.
const now = new Date();
now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
dateInput.value = now.toISOString().slice(0, 10);

// textContent, never innerHTML: categories are user input.
function fillRows(id, rows) {
  document.getElementById(id).replaceChildren(
    ...rows.map((values) => {
      const row = document.createElement("tr");
      for (const value of values) {
        const cell = document.createElement("td");
        cell.textContent = value;
        row.append(cell);
      }
      return row;
    }),
  );
}

async function getJson(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

async function loadExpenses() {
  const listError = document.getElementById("list-error");
  try {
    const [expenses, summary] = await Promise.all([
      getJson("/api/expenses"),
      getJson("/api/summary"),
    ]);
    fillRows("expense-rows", expenses.map((e) => [e.date, e.category, e.amount]));
    fillRows("category-rows", summary.categories.map((c) => [c.category, c.total]));
    document.getElementById("categories").replaceChildren(
      ...summary.categories.map((c) => new Option(c.category, c.category)),
    );
    document.getElementById("total").textContent = summary.total;
    document.getElementById("list").hidden = expenses.length === 0;
    document.getElementById("list-empty").hidden = expenses.length > 0;
    listError.hidden = true;
  } catch {
    listError.textContent = "The saved expenses could not be loaded. Reload the page to try again.";
    listError.hidden = false;
  }
}

loadExpenses();

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (submitButton.disabled) return;
  errorBox.hidden = true;
  savedMessage.hidden = true;

  const amount = amountInput.value.replace(",", ".");
  const validAmount = /^[0-9]+(?:\.[0-9]{1,2})?$/.test(amount) && /[1-9]/.test(amount);
  amountInput.setCustomValidity(
    validAmount ? "" : "Enter a positive amount with up to two decimal places. Use a comma or period.",
  );
  categoryInput.setCustomValidity(
    categoryInput.value.trim() ? "" : "Enter a category, not just spaces.",
  );
  if (!form.reportValidity()) return;

  submitButton.disabled = true;
  submitButton.textContent = "Submitting…";

  try {
    const response = await fetch("/api/expenses", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        amount,
        category: categoryInput.value,
        date: dateInput.value,
      }),
    });

    const body = await response.json().catch(() => null);
    if (response.status !== 201) {
      const labels = { amount: "Amount", category: "Category", date: "Date" };
      const fieldErrors = body?.error?.fields;
      const details = fieldErrors && typeof fieldErrors === "object"
        ? Object.entries(fieldErrors)
          .filter(([, message]) => typeof message === "string")
          .map(([field, message]) => `${labels[field] || field}: ${message}`)
          .join(" ")
        : "";
      const message = typeof body?.error?.message === "string" ? body.error.message : "";
      throw new Error(details || message || `Submission failed (HTTP ${response.status}). Please try again.`);
    }

    // Keep the date: several expenses often belong to the same day.
    amountInput.value = "";
    categoryInput.value = "";
    savedMessage.hidden = false;
    await loadExpenses();
    amountInput.focus();
  } catch (error) {
    errorBox.textContent = error instanceof TypeError
      ? "Unable to reach the server. Check your connection and try again."
      : error.message;
    errorBox.hidden = false;
  } finally {
    submitButton.disabled = false;
    submitButton.textContent = "Add expense";
  }
});
