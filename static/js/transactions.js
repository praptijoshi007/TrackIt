const API_BASE = "";
const storedUserId = localStorage.getItem("user_id");

if (!storedUserId || storedUserId === "undefined" || storedUserId === "null") {
  alert("You must log in first!");
  window.location.href = "/login-page";
}

const form = document.getElementById("transactionForm");
const transactionList = document.getElementById("transactionList");
const uploadForm = document.getElementById("uploadForm");
const fileInput = document.getElementById("fileUpload");

// --- Fetch & display transactions ---
async function fetchTransactions() {
  try {
    const res = await fetch(`${API_BASE}/data/transactions`, {
      credentials: "include",
    });

    if (res.status === 401) {
      localStorage.removeItem("user_id");
      window.location.href = "/login-page";
      return;
    }

    const data = await res.json();

    transactionList.innerHTML = "";

    if (res.ok && data.length > 0) {
      data.forEach((t) => {
        const li = document.createElement("li");
        li.classList.add("transaction-item");
        li.innerHTML = `
          <span>
            <strong>${t.type.toUpperCase()}</strong> | ₹${t.amount} | ${t.category} | 
            ${new Date(t.timestamp).toLocaleString()}
          </span>
          <div class="actions">
            <button class="btn-edit" data-id="${t.id}">✏️ Edit</button>
            <button class="btn-delete" data-id="${t.id}">🗑️ Delete</button>
          </div>
        `;
        transactionList.appendChild(li);
      });

      attachActionListeners();
    } else {
      transactionList.innerHTML = "<li>No transactions yet.</li>";
    }
  } catch (err) {
    console.error("Error fetching transactions:", err);
  }
}

// --- Handle manual transaction form submit ---
form.addEventListener("submit", async (e) => {
  e.preventDefault();

  const amount = document.getElementById("amount").value;
  const category = document.getElementById("category").value;
  const type = document.getElementById("type").value;

  try {
    const res = await fetch(`${API_BASE}/data/transactions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({
        amount: parseFloat(amount),
        category,
        transaction_type: type,
      }),
    });

    const data = await res.json();

    if (res.ok) {
      form.reset();
      await fetchTransactions();
      // Trigger dashboard refresh in other tabs/windows
      localStorage.setItem("transaction_updated", Date.now().toString());
      localStorage.removeItem("transaction_updated"); // Remove immediately to allow future triggers
      // If dashboard is open in same window, refresh it
      if (window.opener || window.parent !== window) {
        try {
          window.opener?.postMessage({ type: "refresh_dashboard" }, "*");
          window.parent?.postMessage({ type: "refresh_dashboard" }, "*");
        } catch (e) {}
      }
    } else {
      alert("Error: " + data.message);
    }
  } catch (err) {
    console.error("Transaction submit error:", err);
  }
});

// --- Handle CSV upload ---
uploadForm.addEventListener("submit", async (e) => {
  e.preventDefault();

  const file = fileInput.files[0];
  if (!file) {
    alert("Please select a CSV file first!");
    return;
  }

  const formData = new FormData();
  formData.append("file", file);

  try {
    const res = await fetch(`${API_BASE}/data/transactions/upload`, {
      method: "POST",
      credentials: "include",
      body: formData,
    });

    const data = await res.json();

    if (res.ok) {
      alert(data.message || "CSV uploaded successfully!");
      await fetchTransactions();
      // Trigger dashboard refresh
      localStorage.setItem("transaction_updated", Date.now().toString());
      localStorage.removeItem("transaction_updated");
    } else {
      alert("Error: " + data.message);
    }
  } catch (err) {
    console.error("CSV upload error:", err);
  }
});

// --- Attach edit/delete handlers ---
function attachActionListeners() {
  document.querySelectorAll(".btn-delete").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const txnId = btn.dataset.id;
      if (!confirm("Delete this transaction?")) return;

      try {
        const res = await fetch(`${API_BASE}/data/transactions/${txnId}`, {
          method: "DELETE",
          credentials: "include",
        });
        if (res.status === 401) {
          localStorage.removeItem("user_id");
          window.location.href = "/login-page";
          return;
        }
        await fetchTransactions();
        // Trigger dashboard refresh
        localStorage.setItem("transaction_updated", Date.now().toString());
        localStorage.removeItem("transaction_updated");
      } catch (err) {
        console.error("Delete error:", err);
      }
    });
  });

  document.querySelectorAll(".btn-edit").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const txnId = btn.dataset.id;
      const newAmount = prompt("Enter new amount:");
      const newCategory = prompt("Enter new category:");
      const newType = prompt("Enter new type (income/expense):");

      if (!newAmount || !newCategory || !newType) return;

      try {
        const res = await fetch(`${API_BASE}/data/transactions/${txnId}`, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          credentials: "include",
          body: JSON.stringify({
            amount: parseFloat(newAmount),
            category: newCategory,
            transaction_type: newType,
          }),
        });
        if (res.status === 401) {
          localStorage.removeItem("user_id");
          window.location.href = "/login-page";
          return;
        }
        await fetchTransactions();
        // Trigger dashboard refresh
        localStorage.setItem("transaction_updated", Date.now().toString());
        localStorage.removeItem("transaction_updated");
      } catch (err) {
        console.error("Edit error:", err);
      }
    });
  });
}

// --- Load transactions on page ready ---
document.addEventListener("DOMContentLoaded", fetchTransactions);
