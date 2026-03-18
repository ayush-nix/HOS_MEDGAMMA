/**
 * C2D Upload Handler — Drag & drop + file input upload with progress.
 */
(function () {
    const dropzone = document.getElementById('dropzone');
    const fileInput = document.getElementById('fileInput');
    const progressDiv = document.getElementById('uploadProgress');
    const progressFill = document.getElementById('progressFill');
    const progressText = document.getElementById('progressText');
    const resultDiv = document.getElementById('uploadResult');

    if (!dropzone) return;

    // Click to browse
    dropzone.addEventListener('click', () => fileInput.click());

    // Drag events
    dropzone.addEventListener('dragover', e => {
        e.preventDefault();
        dropzone.classList.add('drag-over');
    });
    dropzone.addEventListener('dragleave', () => {
        dropzone.classList.remove('drag-over');
    });
    dropzone.addEventListener('drop', e => {
        e.preventDefault();
        dropzone.classList.remove('drag-over');
        const files = e.dataTransfer.files;
        if (files.length > 0) uploadFile(files[0]);
    });

    // File input change
    fileInput.addEventListener('change', () => {
        if (fileInput.files.length > 0) uploadFile(fileInput.files[0]);
    });

    async function uploadFile(file) {
        // Show progress
        dropzone.style.display = 'none';
        progressDiv.style.display = 'block';
        resultDiv.style.display = 'none';
        progressFill.style.width = '20%';
        progressText.textContent = `Uploading ${file.name} ...`;

        const formData = new FormData();
        formData.append('file', file);

        try {
            progressFill.style.width = '40%';
            progressText.textContent = 'Processing & analyzing...';

            const resp = await fetch('/api/upload', {
                method: 'POST',
                body: formData,
            });

            progressFill.style.width = '80%';

            if (!resp.ok) {
                const err = await resp.json();
                throw new Error(err.detail || 'Upload failed');
            }

            const data = await resp.json();
            progressFill.style.width = '100%';
            progressText.textContent = 'Done!';

            // Show result
            setTimeout(() => {
                progressDiv.style.display = 'none';
                resultDiv.style.display = 'block';
                resultDiv.innerHTML = `
                    <div class="result-success">
                        <h3>✅ Upload Successful</h3>
                        <p><strong>${file.name}</strong> — ${data.rows} rows × ${data.cols} columns</p>
                        ${data.warnings && data.warnings.length > 0
                            ? '<p style="margin-top:0.5rem;font-size:0.85rem;opacity:0.8">⚠️ ' + data.warnings.join(' | ') + '</p>'
                            : ''}
                        <a href="/dashboard/${data.file_id}" class="btn-primary" style="display:inline-block;margin-top:1rem;">
                            Open Dashboard →
                        </a>
                    </div>
                `;
            }, 500);

        } catch (err) {
            progressDiv.style.display = 'none';
            resultDiv.style.display = 'block';
            resultDiv.innerHTML = `
                <div class="result-error">
                    <h3>❌ Upload Failed</h3>
                    <p>${err.message}</p>
                    <button onclick="location.reload()" class="btn-primary" style="margin-top:1rem;">Try Again</button>
                </div>
            `;
        }
    }
})();
