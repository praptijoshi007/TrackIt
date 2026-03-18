const API_BASE = "";
let userId = localStorage.getItem("user_id");

console.log("=== DASHBOARD DEBUG START ===");
console.log("Raw user_id from localStorage:", userId);
console.log("Type of user_id:", typeof userId);

if (!userId || userId === "undefined" || userId === "null") {
    console.log("❌ No valid user_id found, redirecting to login");
    alert("You must log in first!");
    window.location.href = "/login-page";
} else {
    userId = parseInt(userId);
    console.log("✅ Parsed user_id:", userId, "Type:", typeof userId);
}

function formatCurrency(value) {
    const amount = Number(value) || 0;
    return "₹" + amount.toLocaleString("en-IN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
    });
}

function formatPercent(value, isRatio = false) {
    if (value === null || value === undefined || Number.isNaN(value)) {
        return "—";
    }
    const scaled = isRatio ? value * 100 : value;
    return `${scaled.toFixed(1)}%`;
}

function formatDateTime(value) {
    if (!value) return "No due date";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) {
        return value;
    }
    return date.toLocaleString(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
    });
}

function formatRelativeMinutes(minutes) {
    if (minutes === null || minutes === undefined || Number.isNaN(minutes)) {
        return "";
    }

    const absMinutes = Math.abs(minutes);
    if (absMinutes < 1) {
        return minutes >= 0 ? "Due now" : "Just overdue";
    }
    if (absMinutes < 60) {
        const mins = Math.round(absMinutes);
        return minutes > 0 ? `in ${mins} min` : `${mins} min ago`;
    }

    const hours = absMinutes / 60;
    if (hours < 24) {
        const hrs = Math.round(hours * 10) / 10;
        return minutes > 0 ? `in ${hrs} hrs` : `${hrs} hrs ago`;
    }

    const days = hours / 24;
    const roundedDays = Math.round(days * 10) / 10;
    return minutes > 0 ? `in ${roundedDays} days` : `${roundedDays} days ago`;
}

const notifiedReminders = new Set();

async function loadDashboard() {
    try {
        // ✅ FIX: use the actual Flask endpoint with cache-busting
        const timestamp = new Date().getTime();
        const dashboardUrl = `${API_BASE}/data/dashboard?_t=${timestamp}`;
        console.log("📡 Making request to:", dashboardUrl);

        const res = await fetch(dashboardUrl, {
            credentials: "include", // ✅ ensure session cookie is sent
            cache: "no-cache", // ✅ prevent caching
            headers: {
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache",
                "Expires": "0"
            }
        });
        console.log("📊 Response status:", res.status);
        console.log("📊 Response ok:", res.ok);

        const responseText = await res.text();
        console.log("📊 Raw response:", responseText);


        let data;
        try {
            data = JSON.parse(responseText);
            console.log("✅ Parsed JSON data:", data);
        } catch (parseError) {
            console.error("❌ JSON Parse Error:", parseError);
            console.error("❌ Response was not valid JSON:", responseText);
            alert(
                `Server returned invalid JSON. Response: ${responseText.substring(
                    0,
                    100
                )}...`
            );
            return;
        }

        if (!res.ok) {
            if (res.status === 401) {
                console.log("❌ Session expired. Redirecting to login.");
                localStorage.removeItem("user_id");
                window.location.href = "/login-page";
                return;
            }
            console.error("❌ API Error Response:", data);
            alert(
                `Dashboard API Error (${res.status}): ${
                    data.message || "Unknown error"
                }`
            );
            return;
        }

        if (!data.summary) {
            console.error("❌ Missing summary in response:", data);
            alert("Invalid dashboard data structure");
            return;
        }

        console.log("💰 Summary data:", data.summary);
        console.log("📈 Charts data:", data.charts ? "Present" : "Missing");

        const totalIncome = data.summary.total_income || 0;
        const totalExpenses = data.summary.total_expense || 0;
        const balance = data.summary.balance || 0;

        console.log(`💵 Setting income: ₹${totalIncome}`);
        console.log(`💸 Setting expenses: ₹${totalExpenses}`);
        console.log(`💰 Setting balance: ₹${balance}`);

        const incomeElement = document.getElementById("totalIncome");
        const expensesElement = document.getElementById("totalExpenses");
        const balanceElement = document.getElementById("balance");

        if (incomeElement) {
            incomeElement.textContent = formatCurrency(totalIncome);
            console.log("✅ Updated income element");
        } else {
            console.error("❌ Income element not found");
        }

        if (expensesElement) {
            expensesElement.textContent = formatCurrency(totalExpenses);
            console.log("✅ Updated expenses element");
        } else {
            console.error("❌ Expenses element not found");
        }

        if (balanceElement) {
            balanceElement.textContent = formatCurrency(balance);
            const balanceCard = document.getElementById("balanceCard");
            if (balanceCard) {
                if (balance >= 0) {
                    balanceElement.className = "positive";
                } else {
                    balanceElement.className = "negative";
                }
            }
            console.log("✅ Updated balance element");
        } else {
            console.error("❌ Balance element not found");
        }

        console.log("🎨 Processing charts...");
        const categoryChart = document.getElementById("categoryChart");
        const trendChart = document.getElementById("trendChart");
        const categoryBox = document.getElementById("categoryChartBox");
        const trendBox = document.getElementById("trendChartBox");
        const monthlyChart = document.getElementById("monthlyChart");
        const savingsChart = document.getElementById("savingsChart");
        const monthlyBox = document.getElementById("monthlyChartBox");
        const savingsBox = document.getElementById("savingsChartBox");

        // Category Chart
        if (data.charts && data.charts.pie) {
            console.log("✅ Pie chart data received, updating image");
            if (categoryChart) {
                categoryChart.src = "data:image/png;base64," + data.charts.pie;
                categoryChart.style.display = "block";
                categoryChart.onload = () =>
                    console.log("✅ Pie chart image loaded");
                categoryChart.onerror = () =>
                    console.error("❌ Pie chart image failed to load");
            }
            if (categoryBox) {
                const loadingElem = categoryBox.querySelector(".loading");
                if (loadingElem) loadingElem.style.display = "none"; // ✅ safe null check
            }
        } else {
            console.log("❌ No pie chart data received");
            if (categoryBox) {
                categoryBox.innerHTML =
                    "<h3>Spending by Category</h3><p>No expense data available for category chart</p>";
            }
        }

        // Trend Chart
        if (data.charts && data.charts.trend) {
            console.log("✅ Trend chart data received, updating image");
            if (trendChart) {
                trendChart.src =
                    "data:image/png;base64," + data.charts.trend;
                trendChart.style.display = "block";
                trendChart.onload = () =>
                    console.log("✅ Trend chart image loaded");
                trendChart.onerror = () =>
                    console.error("❌ Trend chart image failed to load");
            }
            if (trendBox) {
                const loadingElem = trendBox.querySelector(".loading");
                if (loadingElem) loadingElem.style.display = "none"; // ✅ safe null check
            }
        } else {
            console.log("❌ No trend chart data received");
            if (trendBox) {
                trendBox.innerHTML =
                    "<h3>Income vs Expenses Over Time</h3><p>No transaction data available for trend chart</p>";
            }
        }

        // Monthly Chart
        if (data.charts && data.charts.monthly) {
            console.log("✅ Monthly chart data received, updating image");
            if (monthlyChart) {
                monthlyChart.src = "data:image/png;base64," + data.charts.monthly;
                monthlyChart.style.display = "block";
            }
            if (monthlyBox) {
                const loadingElem = monthlyBox.querySelector(".loading");
                if (loadingElem) loadingElem.style.display = "none";
            }
        } else if (monthlyBox) {
            monthlyBox.innerHTML =
                "<h3>Monthly Income vs Expense</h3><p>We need more monthly data to build this chart.</p>";
        }

        // Savings Chart
        if (data.charts && data.charts.savings) {
            console.log("✅ Savings chart data received, updating image");
            if (savingsChart) {
                savingsChart.src = "data:image/png;base64," + data.charts.savings;
                savingsChart.style.display = "block";
            }
            if (savingsBox) {
                const loadingElem = savingsBox.querySelector(".loading");
                if (loadingElem) loadingElem.style.display = "none";
            }
        } else if (savingsBox) {
            savingsBox.innerHTML =
                "<h3>Monthly Net Savings Trend</h3><p>Add a couple of months of data to unlock this insight.</p>";
        }

        // Heatmap Chart
        const heatmapChart = document.getElementById("heatmapChart");
        const heatmapBox = document.getElementById("heatmapChartBox");
        if (data.charts && data.charts.heatmap) {
            console.log("✅ Heatmap chart data received, updating image");
            if (heatmapChart) {
                heatmapChart.src = "data:image/png;base64," + data.charts.heatmap;
                heatmapChart.style.display = "block";
            }
            if (heatmapBox) {
                const loadingElem = heatmapBox.querySelector(".loading");
                if (loadingElem) loadingElem.style.display = "none";
            }
        } else if (heatmapBox) {
            heatmapBox.innerHTML =
                "<h3>Expenditure Heatmap</h3><p>Add expense transactions to see your spending patterns visualized.</p>";
        }

        // Planning summary
        const planningSummary = document.getElementById("planningSummary");
        const planningResult = document.getElementById("planningResult");
        if (planningSummary) {
            if (data.planning && data.planning.latest_month) {
                const latestMonth = data.planning.latest_month;
                const latestIncome = formatCurrency(data.planning.latest_income);
                const latestExpense = formatCurrency(data.planning.latest_expense);
                const latestSavings = formatCurrency(data.planning.latest_savings);
                const avgIncome = formatCurrency(data.planning.avg_income);
                const avgExpense = formatCurrency(data.planning.avg_expense);
                const avgSavings = formatCurrency(data.planning.avg_savings || 0);
                const savingsRate = formatPercent(
                    data.planning.savings_rate || 0,
                    true
                );
                planningSummary.innerHTML = `
                    Latest month (${latestMonth}): Income ${latestIncome}, Expenses ${latestExpense}, Savings ${latestSavings} (${savingsRate} of income).<br>
                    Rolling averages — Income ${avgIncome}, Expenses ${avgExpense}, Net savings ${avgSavings}.
                `;
            } else {
                planningSummary.textContent =
                    "Add more transactions to build your personalised savings plan.";
            }
        }
        if (planningResult) {
            planningResult.style.display = "none";
        }

        if (totalIncome === 0 && totalExpenses === 0) {
            console.log("ℹ️ No transactions found, showing welcome message");
            const dashboardContainer = document.querySelector(
                ".dashboard-container"
            );
            if (
                dashboardContainer &&
                !dashboardContainer.querySelector(".no-data")
            ) {
                const noDataMessage = document.createElement("div");
                noDataMessage.className = "no-data";
                noDataMessage.innerHTML = `
                    <h3>Welcome to your Dashboard!</h3>
                    <p>You haven't added any transactions yet. <a href="/transactions">Add your first transaction</a> to see your financial summary and charts.</p>
                `;
                dashboardContainer.appendChild(noDataMessage);
            }
        }

        console.log("✅ Dashboard loaded successfully!");
    } catch (err) {
        console.error("❌ FATAL ERROR loading dashboard:", err);
        console.error("❌ Error stack:", err.stack);
        alert(
            `Failed to load dashboard: ${err.message}\n\nCheck browser console for details.`
        );
    }
}

// Add navigation helper functions
function goToTransactions() {
    window.location.href = "/transactions";
}

function addNewTransaction() {
    window.location.href = "/transactions";
}

async function runPredictions(event) {
    console.log("🤖 Running instant forecast...");
    const button = event?.target || document.querySelector('button[onclick="runPredictions()"]');
    
    // Show loading state
    if (button) {
        const originalText = button.textContent;
        button.disabled = true;
        button.textContent = "⚡ Generating...";
        button.style.opacity = "0.7";
        
        try {
            const startTime = Date.now();
            const res = await fetch(`${API_BASE}/data/predict/run`, {
                method: "POST",
                credentials: "include",
            });
            
            const data = await res.json();
            const elapsed = ((Date.now() - startTime) / 1000).toFixed(1);
            
            if (data.success) {
                // Instant redirect - no alert delay
                window.location.href = "/data/predict";
            } else {
                button.disabled = false;
                button.textContent = originalText;
                button.style.opacity = "1";
                alert(`❌ ${data.message || "Failed to generate predictions"}`);
            }
        } catch (err) {
            console.error("Prediction error:", err);
            button.disabled = false;
            button.textContent = originalText;
            button.style.opacity = "1";
            alert("❌ Failed to generate predictions. Please try again.");
        }
    } else {
        // Fallback if button not found
        window.location.href = "/data/predict/run";
    }
}

function refreshDashboard() {
    console.log("🔄 Refreshing dashboard...");
    loadDashboard();
}

// Listen for storage events to refresh when transactions are added/updated in other tabs
window.addEventListener("storage", (e) => {
    if (e.key === "dashboard_refresh" || e.key === "transaction_updated") {
        console.log("🔄 Transaction updated in another tab, refreshing dashboard...");
        loadDashboard();
    }
});

// Refresh when page becomes visible (user switches back to tab)
document.addEventListener("visibilitychange", () => {
    if (!document.hidden) {
        console.log("🔄 Page visible, refreshing dashboard...");
        loadDashboard();
    }
});

// Refresh when navigating to dashboard (page focus)
window.addEventListener("focus", () => {
    console.log("🔄 Window focused, refreshing dashboard...");
    loadDashboard();
});

// Listen for postMessage from transactions page
window.addEventListener("message", (event) => {
    if (event.data && event.data.type === "refresh_dashboard") {
        console.log("🔄 Received refresh message, refreshing dashboard...");
        loadDashboard();
    }
});

// Also check localStorage periodically for same-tab updates (storage event only fires in other tabs)
let lastTransactionUpdate = localStorage.getItem("transaction_updated");
setInterval(() => {
    const currentUpdate = localStorage.getItem("transaction_updated");
    if (currentUpdate && currentUpdate !== lastTransactionUpdate) {
        console.log("🔄 Transaction updated detected, refreshing dashboard...");
        lastTransactionUpdate = currentUpdate;
        loadDashboard();
    }
}, 1000); // Check every second

const planningForm = document.getElementById("planningForm");
if (planningForm) {
    planningForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        console.log("🧮 Calculating financial plan...");
        const targetInput = document.getElementById("planningTarget");
        const planningResult = document.getElementById("planningResult");

        if (!planningResult) {
            console.error("Planning result container missing");
            return;
        }

        const targetValue = parseFloat(targetInput.value);
        if (!targetValue || targetValue <= 0) {
            planningResult.style.display = "block";
            planningResult.innerHTML =
                "<p>Please enter a positive savings target.</p>";
            return;
        }

        try {
            const res = await fetch(`${API_BASE}/data/plan`, {
                method: "POST",
                credentials: "include",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ target: targetValue }),
            });

            const planData = await res.json();
            planningResult.style.display = "block";

            if (!res.ok) {
                planningResult.innerHTML = `<p>${planData.message || "Unable to build plan. Add more data and try again."}</p>`;
                return;
            }

            const heading =
                planData.status === "on_track"
                    ? "You're on track! 🎉"
                    : "Recommended Actions";

            const summary = planData.summary || {};
            const metrics = planData.metrics || {};
            const actionsHtml =
                planData.actions && planData.actions.length
                    ? `<ul>${planData.actions
                          .map((action) => `<li>${action}</li>`)
                          .join("")}</ul>`
                    : "";
            const categoryHtml =
                planData.category_suggestions &&
                planData.category_suggestions.length
                    ? `<h5>Focus spending cuts</h5><ul>${planData.category_suggestions
                          .map(
                              (cat) =>
                                  `<li>${cat.category}: reduce by ${formatCurrency(
                                      cat.amount
                                  )} (${formatPercent(cat.percent)})</li>`
                          )
                          .join("")}</ul>`
                    : "";
            const metricsHtml = `
                <div class="plan-metrics">
                    <p><strong>Latest month:</strong> ${summary.latest_month || "—"}</p>
                    <p><strong>Target savings:</strong> ${formatCurrency(summary.target || 0)}</p>
                    <p><strong>Current savings:</strong> ${formatCurrency(summary.current_savings || 0)}</p>
                    <p><strong>Average savings:</strong> ${formatCurrency(summary.avg_savings || 0)}</p>
                    <p><strong>Current savings rate:</strong> ${formatPercent(metrics.current_savings_rate || 0, true)}</p>
                    <p><strong>Target savings rate:</strong> ${formatPercent(metrics.target_savings_rate || 0, true)}</p>
                    <p><strong>Income boost needed:</strong> ${
                        metrics.gap_pct_income !== null && metrics.gap_pct_income !== undefined
                            ? formatPercent(metrics.gap_pct_income)
                            : "—"
                    }</p>
                    <p><strong>Expense trim needed:</strong> ${
                        metrics.gap_pct_expense !== null && metrics.gap_pct_expense !== undefined
                            ? formatPercent(metrics.gap_pct_expense)
                            : "—"
                    }</p>
                </div>
            `;

            planningResult.innerHTML = `
                <h4>${heading}</h4>
                <p>${planData.message}</p>
                ${metricsHtml}
                ${actionsHtml ? `<h5>Action plan</h5>${actionsHtml}` : ""}
                ${categoryHtml}
            `;
        } catch (err) {
            console.error("Planning error:", err);
            planningResult.style.display = "block";
            planningResult.innerHTML =
                "<p>Could not calculate plan. Please try again.</p>";
        }
    });
}

const reminderForm = document.getElementById("reminderForm");
const reminderList = document.getElementById("reminderList");

async function loadReminders() {
    if (!reminderList) return;
    try {
        const res = await fetch(`${API_BASE}/data/reminders`, {
            credentials: "include",
        });

        if (res.status === 401) {
            console.log("❌ Session expired while fetching reminders.");
            localStorage.removeItem("user_id");
            window.location.href = "/login-page";
            return;
        }

        if (!res.ok) {
            console.error("Failed to load reminders:", res.status);
            reminderList.innerHTML =
                '<li class="reminder-item">Unable to load reminders right now.</li>';
            return;
        }

        const reminders = await res.json();
        renderReminders(reminders);
        handleReminderAlerts(reminders);
    } catch (err) {
        console.error("Reminder fetch error:", err);
        reminderList.innerHTML =
            '<li class="reminder-item">Unable to load reminders right now.</li>';
    }
}

function renderReminders(reminders) {
    if (!reminderList) return;
    if (!reminders || reminders.length === 0) {
        reminderList.innerHTML =
            '<li class="reminder-item">No reminders yet. Add one above!</li>';
        return;
    }

    reminderList.innerHTML = "";
    reminders.forEach((reminder) => {
        const li = document.createElement("li");
        li.className = `reminder-item ${reminder.status || ""}`;
        li.dataset.id = reminder.id;
        const statusIcon = reminder.completed ? "✅" : 
                          reminder.status === "overdue" ? "🚨" : 
                          reminder.status === "due_soon" ? "⚠️" : "⏰";
        
        li.innerHTML = `
            <div class="reminder-content">
                <h4>${reminder.title}</h4>
                <div class="reminder-meta">
                    <span class="reminder-status-label">${(reminder.status || "")
                        .replace("_", " ")
                        .toUpperCase()}</span>
                    <span class="reminder-time">${formatDateTime(reminder.due_at)}</span>
                    ${reminder.minutes_until_due !== undefined && reminder.minutes_until_due !== null
                        ? `<span class="reminder-relative">${formatRelativeMinutes(reminder.minutes_until_due)}</span>`
                        : ""
                    }
                </div>
                ${
                    reminder.notes
                        ? `<p class="reminder-notes">📝 ${reminder.notes}</p>`
                        : ""
                }
            </div>
            <div class="reminder-actions">
                <button data-action="toggle" title="Mark as ${reminder.completed ? "pending" : "done"}">
                    ${reminder.completed ? "🔁 Restore" : "✅ Mark Done"}
                </button>
                <button data-action="delete" title="Delete reminder">🗑️ Delete</button>
            </div>
        `;
        reminderList.appendChild(li);
    });
}

function handleReminderAlerts(reminders) {
    reminders
        .filter(
            (reminder) =>
                !reminder.completed &&
                (reminder.status === "due_soon" || reminder.status === "overdue")
        )
        .forEach((reminder) => {
            if (notifiedReminders.has(reminder.id)) {
                return;
            }
            const statusText =
                reminder.status === "overdue" ? "overdue" : "coming up soon";
            alert(
                `Reminder: "${reminder.title}" is ${statusText} (${formatDateTime(
                    reminder.due_at
                )}).`
            );
            notifiedReminders.add(reminder.id);
        });
}

if (reminderForm) {
    reminderForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const titleInput = document.getElementById("reminderTitle");
        const dueInput = document.getElementById("reminderDueAt");
        const notesInput = document.getElementById("reminderNotes");

        const payload = {
            title: titleInput.value,
            due_at: dueInput.value,
            notes: notesInput.value,
        };

        try {
            const res = await fetch(`${API_BASE}/data/reminders`, {
                method: "POST",
                credentials: "include",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload),
            });

            const data = await res.json();
            if (!res.ok) {
                alert(data.message || "Could not create reminder.");
                return;
            }

            reminderForm.reset();
            await loadReminders();
        } catch (err) {
            console.error("Failed to create reminder:", err);
            alert("Could not create reminder. Please try again.");
        }
    });
}

if (reminderList) {
    reminderList.addEventListener("click", async (event) => {
        const action = event.target.dataset.action;
        if (!action) return;

        const listItem = event.target.closest("li.reminder-item");
        if (!listItem) return;
        const reminderId = listItem.dataset.id;

        if (action === "delete") {
            if (!confirm("Delete this reminder?")) {
                return;
            }
            try {
                const res = await fetch(
                    `${API_BASE}/data/reminders/${reminderId}`,
                    {
                        method: "DELETE",
                        credentials: "include",
                    }
                );
                if (!res.ok) {
                    const data = await res.json();
                    alert(data.message || "Could not delete reminder.");
                    return;
                }
                notifiedReminders.delete(Number(reminderId));
                await loadReminders();
            } catch (err) {
                console.error("Failed to delete reminder:", err);
            }
        }

        if (action === "toggle") {
            const isCompleted = listItem.classList.contains("completed");
            try {
                const res = await fetch(
                    `${API_BASE}/data/reminders/${reminderId}`,
                    {
                        method: "PUT",
                        credentials: "include",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ completed: !isCompleted }),
                    }
                );
                if (!res.ok) {
                    const data = await res.json();
                    alert(data.message || "Could not update reminder.");
                    return;
                }
                if (!isCompleted) {
                    notifiedReminders.add(Number(reminderId));
                }
                await loadReminders();
            } catch (err) {
                console.error("Failed to update reminder:", err);
            }
        }
    });
}

async function loadGoalRecommendations() {
    const container = document.getElementById("goalRecommendations");
    if (!container) return;
    
    container.style.display = "block";
    container.innerHTML = "<p>Loading AI recommendations...</p>";
    
    try {
        const res = await fetch(`${API_BASE}/data/goal-recommender`, {
            credentials: "include",
        });
        
        if (res.status === 401) {
            localStorage.removeItem("user_id");
            window.location.href = "/login-page";
            return;
        }
        
        const data = await res.json();
        
        if (!data.recommendations || data.recommendations.length === 0) {
            container.innerHTML = `<p>${data.message || "No recommendations available. Add more transaction data."}</p>`;
            return;
        }
        
        const metrics = data.metrics || {};
        let html = `<div class="goal-metrics">
            <h4>Your Financial Profile</h4>
            <p><strong>Current Savings Rate:</strong> ${formatPercent(metrics.current_savings_rate || 0)}</p>
            <p><strong>Avg Monthly Income:</strong> ${formatCurrency(metrics.avg_monthly_income || 0)}</p>
            <p><strong>Avg Monthly Expense:</strong> ${formatCurrency(metrics.avg_monthly_expense || 0)}</p>
        </div>`;
        
        html += `<div class="recommendations-list">`;
        data.recommendations.forEach((rec, idx) => {
            html += `
                <div class="recommendation-card">
                    <h4>${rec.title} (${rec.type.replace("_", " ").toUpperCase()})</h4>
                    <p class="recommendation-amount">${formatCurrency(rec.amount)}</p>
                    <p class="recommendation-description">${rec.description}</p>
                    <p class="recommendation-action"><strong>Action:</strong> ${rec.action}</p>
                    <span class="confidence-badge ${rec.confidence.toLowerCase()}">${rec.confidence} Confidence</span>
                </div>
            `;
        });
        html += `</div>`;
        
        container.innerHTML = html;
    } catch (err) {
        console.error("Goal recommendation error:", err);
        container.innerHTML = "<p>Failed to load recommendations. Please try again.</p>";
    }
}

// Chatbot functionality
async function sendChatMessage() {
    const input = document.getElementById("chatbotInput");
    if (!input) return;
    const message = input.value.trim();
    
    if (!message) return;
    
    // Add user message to chat
    addChatMessage(message, "user");
    input.value = "";
    
    // Show typing indicator
    const typingId = addTypingIndicator();
    
    try {
        const res = await fetch(`${API_BASE}/ai/chat`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            credentials: "include",
            body: JSON.stringify({ message }),
        });
        
        // Remove typing indicator
        removeTypingIndicator(typingId);
        
        if (res.status === 401) {
            localStorage.removeItem("user_id");
            window.location.href = "/login-page";
            return;
        }
        
        const data = await res.json();
        addChatMessage(data.response, "bot");
    } catch (err) {
        removeTypingIndicator(typingId);
        console.error("Chat error:", err);
        addChatMessage("Sorry, I encountered an error. Please try again!", "bot");
    }
}

function sendSuggestion(text) {
    const input = document.getElementById("chatbotInput");
    if (input) {
        input.value = text;
        sendChatMessage();
    }
}

function addChatMessage(text, sender) {
    const messagesContainer = document.getElementById("chatbotMessages");
    if (!messagesContainer) return;
    
    const messageDiv = document.createElement("div");
    messageDiv.className = `chat-message ${sender}-message`;
    
    if (sender === "user") {
        messageDiv.innerHTML = `
            <div class="message-content">
                <p>${escapeHtml(text)}</p>
            </div>
            <div class="message-avatar">👤</div>
        `;
    } else {
        // Parse markdown-like formatting
        const formattedText = formatMessage(text);
        messageDiv.innerHTML = `
            <div class="message-avatar">🤖</div>
            <div class="message-content">
                ${formattedText}
            </div>
        `;
    }
    
    messagesContainer.appendChild(messageDiv);
    messagesContainer.scrollTop = messagesContainer.scrollHeight;
}

function formatMessage(text) {
    // Convert markdown-like formatting to HTML
    let html = text
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        .replace(/\n/g, '<br>');
    
    // Split into paragraphs
    const paragraphs = html.split('<br><br>');
    return paragraphs.map(p => `<p>${p}</p>`).join('');
}

function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
}

function addTypingIndicator() {
    const messagesContainer = document.getElementById("chatbotMessages");
    if (!messagesContainer) return null;
    
    const typingDiv = document.createElement("div");
    const typingId = "typing-" + Date.now();
    typingDiv.id = typingId;
    typingDiv.className = "chat-message bot-message typing-indicator";
    typingDiv.innerHTML = `
        <div class="message-avatar">🤖</div>
        <div class="message-content">
            <div class="typing-dots">
                <span></span><span></span><span></span>
            </div>
        </div>
    `;
    messagesContainer.appendChild(typingDiv);
    messagesContainer.scrollTop = messagesContainer.scrollHeight;
    return typingId;
}

function removeTypingIndicator(id) {
    if (!id) return;
    const typingDiv = document.getElementById(id);
    if (typingDiv) {
        typingDiv.remove();
    }
}

// Theme toggle functionality
function toggleThemeMenu() {
    const menu = document.getElementById("themeMenu");
    if (menu) {
        menu.style.display = menu.style.display === "none" ? "block" : "none";
    }
}

function changeTheme(themeName) {
    // Remove all theme classes
    document.body.classList.remove("theme-neon", "theme-cottage", "theme-pink", "theme-dark");
    
    // Add selected theme class
    document.body.classList.add(`theme-${themeName}`);
    
    // Save to localStorage
    localStorage.setItem("selectedTheme", themeName);
    
    // Update theme menu
    const menu = document.getElementById("themeMenu");
    if (menu) {
        const options = menu.querySelectorAll(".theme-option");
        options.forEach(opt => {
            const onclick = opt.getAttribute("onclick");
            if (onclick) {
                const match = onclick.match(/'(\w+)'/);
                if (match) {
                    const optTheme = match[1];
                    if (optTheme === themeName) {
                        opt.textContent = opt.textContent.replace(" (Current)", "") + " (Current)";
                    } else {
                        opt.textContent = opt.textContent.replace(" (Current)", "");
                    }
                }
            }
        });
    }
    
    // Close menu
    toggleThemeMenu();
}

// Load saved theme on page load
document.addEventListener("DOMContentLoaded", () => {
    const savedTheme = localStorage.getItem("selectedTheme") || "neon";
    changeTheme(savedTheme);
    
    // Allow Enter key to send chatbot message
    const chatbotInput = document.getElementById("chatbotInput");
    if (chatbotInput) {
        chatbotInput.addEventListener("keypress", (e) => {
            if (e.key === "Enter") {
                sendChatMessage();
            }
        });
    }
    
    // Close theme menu when clicking outside
    document.addEventListener("click", (e) => {
        const menu = document.getElementById("themeMenu");
        const button = document.querySelector(".btn-theme");
        if (menu && button && !menu.contains(e.target) && !button.contains(e.target)) {
            menu.style.display = "none";
        }
    });
});

console.log("🚀 Starting dashboard load...");
loadDashboard();
loadReminders();
setInterval(loadReminders, 60000);