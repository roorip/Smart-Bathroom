// Chart.js 세팅
const humiCtx = document.getElementById('humiChart').getContext('2d');
const lightCtx = document.getElementById('lightChart').getContext('2d');

const maxPoints = 50;

const humiData = {
    labels: [],
    datasets: [{
        label: '습도(%)',
        data: [],
        borderWidth: 1,
        fill: false,
        tension: 0.2
    }]
};

const lightData = {
    labels: [],
    datasets: [{
        label: '조도값',
        data: [],
        borderWidth: 1,
        fill: false,
        tension: 0.2
    }]
};

const humiChart = new Chart(humiCtx, {
    type: 'line',
    data: humiData,
    options: {
        animation: false,
        scales: {
            y: { beginAtZero: true }
        }
    }
});

const lightChart = new Chart(lightCtx, {
    type: 'line',
    data: lightData,
    options: {
        animation: false,
        scales: {
            y: { beginAtZero: true }
        }
    }
});

// /status 에서 데이터 가져와서 화면 + 그래프 갱신
async function fetchStatus() {
    try {
        const res = await fetch('/status');
        const data = await res.json();

        // 상단 상태 텍스트
        document.getElementById('s-mode').innerText = data.mode;
        document.getElementById('s-fan').innerText = data.fan ? 'ON' : 'OFF';
        document.getElementById('s-humi').innerText = data.humi + ' %';
        document.getElementById('s-temp').innerText = data.temp + ' ℃';
        document.getElementById('s-dist').innerText = data.dist + ' cm';
        document.getElementById('s-light').innerText = data.light;
        document.getElementById('s-timer').innerText = data.timer_range;
        document.getElementById('info-mode').innerText = data.mode;

        // 로그 갱신
        const logUl = document.getElementById('log-list');
        logUl.innerHTML = '';
        if (data.logs && data.logs.length > 0) {
            data.logs.forEach(line => {
                const li = document.createElement('li');
                li.innerText = line;
                logUl.appendChild(li);
            });
        } else {
            const li = document.createElement('li');
            li.innerText = '아직 로그가 없습니다.';
            logUl.appendChild(li);
        }

        // 그래프 데이터
        const nowLabel = new Date().toLocaleTimeString();

        humiData.labels.push(nowLabel);
        humiData.datasets[0].data.push(data.humi);

        lightData.labels.push(nowLabel);
        lightData.datasets[0].data.push(data.light);

        if (humiData.labels.length > maxPoints) {
            humiData.labels.shift();
            humiData.datasets[0].data.shift();
        }
        if (lightData.labels.length > maxPoints) {
            lightData.labels.shift();
            lightData.datasets[0].data.shift();
        }

        humiChart.update();
        lightChart.update();

    } catch (e) {
        console.error('status fetch error', e);
    }
}

// 2초마다 상태 갱신
setInterval(fetchStatus, 2000);
fetchStatus();
