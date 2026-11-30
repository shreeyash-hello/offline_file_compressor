const form = document.querySelector('#compress-form');
const fileInput = document.querySelector('#files');
const fileList = document.querySelector('#file-list');
const dropZone = document.querySelector('#drop-zone');
const targetControls = document.querySelector('#target-controls');
const qualityControls = document.querySelector('#quality-controls');
const quality = document.querySelector('#quality');
const qualityValue = document.querySelector('#quality-value');
const minimumQuality = document.querySelector('#minimum-quality');
const minimumQualityValue = document.querySelector('#minimum-quality-value');
const submitButton = document.querySelector('#submit-button');
const progressCard = document.querySelector('#progress-card');
const resultsCard = document.querySelector('#results-card');
const resultsList = document.querySelector('#results-list');
const downloadButton = document.querySelector('#download-button');

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function renderFiles() {
  fileList.replaceChildren();
  [...fileInput.files].forEach((file) => {
    const row = document.createElement('div');
    row.className = 'file-chip';
    const name = document.createElement('span');
    const size = document.createElement('b');
    name.textContent = file.name;
    size.textContent = formatBytes(file.size);
    row.append(name, size);
    fileList.append(row);
  });
}

function setMode() {
  const mode = form.elements.mode.value;
  targetControls.classList.toggle('hidden', mode !== 'target');
  qualityControls.classList.toggle('hidden', mode !== 'quality');
  document.querySelectorAll('.mode-option').forEach((option) => {
    option.classList.toggle('selected', option.querySelector('input').checked);
  });
}

fileInput.addEventListener('change', renderFiles);
form.querySelectorAll('input[name="mode"]').forEach((input) => input.addEventListener('change', setMode));
quality.addEventListener('input', () => { qualityValue.value = quality.value; });
minimumQuality.addEventListener('input', () => { minimumQualityValue.value = minimumQuality.value; });

['dragenter', 'dragover'].forEach((eventName) => {
  dropZone.addEventListener(eventName, (event) => {
    event.preventDefault();
    dropZone.classList.add('dragging');
  });
});
['dragleave', 'drop'].forEach((eventName) => {
  dropZone.addEventListener(eventName, (event) => {
    event.preventDefault();
    dropZone.classList.remove('dragging');
  });
});
dropZone.addEventListener('drop', (event) => {
  if (event.dataTransfer.files.length) {
    fileInput.files = event.dataTransfer.files;
    renderFiles();
  }
});

function renderResults(payload) {
  resultsList.replaceChildren();
  payload.results.forEach((result) => {
    const item = document.createElement('article');
    item.className = 'result-item';
    if (result.success) {
      const main = document.createElement('div');
      main.className = 'result-main';
      const name = document.createElement('strong');
      name.textContent = result.name;
      const stat = document.createElement('span');
      stat.className = 'result-stat';
      stat.textContent = result.reduction > 0 ? `${result.reduction}% smaller` : 'Processed';
      main.append(name, stat);

      const meta = document.createElement('div');
      meta.className = 'result-meta';
      meta.textContent = `${result.originalSize} → ${result.compressedSize}`;
      item.append(main, meta);

      if (result.warnings?.length) {
        const warnings = document.createElement('ul');
        warnings.className = 'warning-list';
        result.warnings.forEach((message) => {
          const warning = document.createElement('li');
          warning.textContent = message;
          warnings.append(warning);
        });
        item.append(warnings);
      }
    } else {
      const name = document.createElement('strong');
      name.textContent = result.name;
      const error = document.createElement('div');
      error.className = 'result-error';
      error.textContent = result.error;
      item.append(name, error);
    }
    resultsList.append(item);
  });

  downloadButton.href = payload.downloadUrl;
  downloadButton.download = payload.downloadName;
  downloadButton.textContent = `Download ${payload.downloadName}`;
  resultsCard.classList.remove('hidden');
  resultsCard.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  resultsCard.classList.add('hidden');
  resultsList.replaceChildren();
  if (!fileInput.files.length) {
    fileInput.click();
    return;
  }

  const body = new FormData(form);
  submitButton.disabled = true;
  progressCard.classList.remove('hidden');

  try {
    const response = await fetch('/api/compress', { method: 'POST', body });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || 'Compression failed.');
    downloadButton.classList.remove('hidden');
    renderResults(payload);
  } catch (error) {
    resultsList.innerHTML = '';
    const banner = document.createElement('div');
    banner.className = 'error-banner';
    banner.textContent = error.message;
    resultsList.append(banner);
    resultsCard.classList.remove('hidden');
    downloadButton.classList.add('hidden');
  } finally {
    progressCard.classList.add('hidden');
    submitButton.disabled = false;
  }
});

setMode();
