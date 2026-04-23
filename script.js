const API = 'http://localhost:8000';

let currentFormat = 'csv';
let lastData = null;
let lastFields = [];

// Format toggle
document.querySelectorAll('.toggle').forEach(btn => {
    btn.addEventListener('click', () => {
        document.querySelectorAll('.toggle').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        currentFormat = btn.dataset.val;
    });
});

async function runScrape() {
    const url = document.getElementById('url').value.trim();
    const fieldsRaw = document.getElementById('fields').value.trim();

    if (!url) return showError('Please enter a website URL.');
    if (!fieldsRaw) return showError('Please enter at least one field to extract.');

    const fields = fieldsRaw.split('\n').map(f => f.trim()).filter(Boolean);

    hideAll();
    setLoading(true);
    showStatus('Fetching page…');

    try {
        const res = await fetch(`${API}/scrape`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ url, fields, output_format: currentFormat })
        });

        const json = await res.json();

        if (!res.ok) {
            throw new Error(json.detail || 'Scraping failed.');
        }

        setLoading(false);
        hideStatus();
        lastData = json;
        lastFields = fields;
        renderResults(json, fields);

    } catch (err) {
        setLoading(false);
        hideStatus();
        showError(err.message || 'Could not connect to backend. Make sure the server is running on port 8000.');
    }
}

function renderResults(data, fields) {
    document.getElementById('results').classList.remove('hidden');
    document.getElementById('error-box').classList.add('hidden');

    document.getElementById('row-count').textContent = `${data.total_rows} rows`;
    document.getElementById('col-count').textContent = `${fields.length} fields`;

    if (data.format === 'csv') {
        renderTable(data.data, fields);
        document.getElementById('json-view').classList.add('hidden');
    } else {
        document.getElementById('data-table').innerHTML = '';
        document.getElementById('table-wrap') && (document.querySelector('.table-wrap').style.display = 'none');
        const jv = document.getElementById('json-view');
        jv.classList.remove('hidden');
        jv.textContent = JSON.stringify(data.data, null, 2);
        document.querySelector('.table-wrap').style.display = 'none';
    }
}

function renderTable(csvText, fields) {
    const table = document.getElementById('data-table');
    const wrap = document.querySelector('.table-wrap');
    wrap.style.display = '';

    const lines = csvText.trim().split('\n');
    if (lines.length < 2) {
        table.innerHTML = '<tr><td>No data found.</td></tr>';
        return;
    }

    const headers = lines[0].split(',').map(h => h.replace(/^"|"$/g, '').trim());

    let html = '<thead><tr>';
    html += '<th>#</th>';
    headers.forEach(h => { html += `<th>${escHtml(h)}</th>`; });
    html += '</tr></thead><tbody>';

    for (let i = 1; i < lines.length; i++) {
        const cols = smartSplitCSV(lines[i]);
        html += `<tr><td style="color:var(--muted);font-family:var(--mono);font-size:0.7rem">${i}</td>`;
        cols.forEach(c => {
            const val = c.replace(/^"|"$/g, '').trim();
            const isUrl = val.startsWith('http');
            if (isUrl) {
                html += `<td><a href="${escHtml(val)}" target="_blank" style="color:var(--accent);text-decoration:none;">${escHtml(truncate(val, 40))}</a></td>`;
            } else {
                html += `<td title="${escHtml(val)}">${escHtml(truncate(val, 60))}</td>`;
            }
        });
        html += '</tr>';
    }
    html += '</tbody>';
    table.innerHTML = html;
}

function smartSplitCSV(line) {
    const result = [];
    let cur = '';
    let inQ = false;
    for (let i = 0; i < line.length; i++) {
        const ch = line[i];
        if (ch === '"') { inQ = !inQ; }
        else if (ch === ',' && !inQ) { result.push(cur); cur = ''; }
        else { cur += ch; }
    }
    result.push(cur);
    return result;
}

function downloadFile() {
    if (!lastData) return;
    let content, type, ext;
    if (lastData.format === 'csv') {
        content = lastData.data;
        type = 'text/csv';
        ext = 'csv';
    } else {
        content = JSON.stringify(lastData.data, null, 2);
        type = 'application/json';
        ext = 'json';
    }
    const blob = new Blob([content], { type });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `dataset_${Date.now()}.${ext}`;
    a.click();
}

function copyData() {
    if (!lastData) return;
    const text = lastData.format === 'csv' ? lastData.data : JSON.stringify(lastData.data, null, 2);
    navigator.clipboard.writeText(text).then(() => {
        const btn = document.querySelector('.action-btn');
        const orig = btn.textContent;
        btn.textContent = '✓ Copied!';
        setTimeout(() => btn.textContent = orig, 2000);
    });
}

function showStatus(msg) {
    document.getElementById('status-msg').textContent = msg;
    document.getElementById('status-bar').classList.remove('hidden');
}

function hideStatus() {
    document.getElementById('status-bar').classList.add('hidden');
}

function showError(msg) {
    document.getElementById('error-msg').textContent = msg;
    document.getElementById('error-box').classList.remove('hidden');
}

function setLoading(on) {
    const btn = document.getElementById('scrape-btn');
    const text = document.getElementById('btn-text');
    const loader = document.getElementById('btn-loader');
    btn.disabled = on;
    text.classList.toggle('hidden', on);
    loader.classList.toggle('hidden', !on);
}

function hideAll() {
    document.getElementById('results').classList.add('hidden');
    document.getElementById('error-box').classList.add('hidden');
}

function escHtml(str) {
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
}

function truncate(str, n) {
    return str.length > n ? str.slice(0, n) + '…' : str;
}

// Allow Enter in URL field to trigger scrape
document.getElementById('url').addEventListener('keydown', e => {
    if (e.key === 'Enter') runScrape();
});