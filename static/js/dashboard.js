let periodChart = null;

async function refreshDashboard() {
    const res = await fetch("/api/dashboard_stats");
    const data = await res.json();
    const s = data.summary;

    document.getElementById("stat-total").innerText = s.total;
    document.getElementById("stat-present").innerText = s.present;
    document.getElementById("stat-absent").innerText = s.absent;
    document.getElementById("stat-percent").innerText = s.percent + "%";
    document.getElementById("stat-period").innerText = s.period;

    const ctx = document.getElementById("periodChart").getContext("2d");
    const chartData = {
        labels: ["Present", "Absent"],
        datasets: [{
            data: [s.present, s.absent],
            backgroundColor: ["#28a745", "#dc3545"],
        }]
    };

    if (periodChart) {
        periodChart.data = chartData;
        periodChart.update();
    } else {
        periodChart = new Chart(ctx, {
            type: "doughnut",
            data: chartData,
            options: { responsive: true }
        });
    }

    const list = document.getElementById("recent-list");
    list.innerHTML = "";
    if (data.recent.length === 0) {
        list.innerHTML = '<li class="list-group-item text-muted">No attendance marked yet today.</li>';
    } else {
        data.recent.forEach(r => {
            const li = document.createElement("li");
            li.className = "list-group-item d-flex justify-content-between";
            li.innerHTML = `<span>${r.time} &mdash; ${r.name} (${r.roll_no})</span>
                             <span class="badge bg-success">${r.status}</span>`;
            list.appendChild(li);
        });
    }
}

refreshDashboard();
setInterval(refreshDashboard, 10000); // refresh every 10s
