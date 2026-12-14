CSS = """
body.ff-theme-light {
    color-scheme: light;
    --body-background-fill: #eaf2ff;
    --background-fill-primary: #f4f8ff;
    --background-fill-secondary: #eaf2ff;
    --background-fill-tertiary: #dce9fb;
    --body-text-color: #173354;
    --body-text-color-subdued: #5d7493;
    --border-color-primary: #c5d7f0;
    --block-background-fill: #f4f8ff;
    --block-border-color: #c5d7f0;
    --input-background-fill: #f4f8ff;
    --input-border-color: #b7cdea;
    --input-border-color-focus: #2563eb;
    --button-primary-background-fill: #2563eb;
    --button-primary-background-fill-hover: #1d4ed8;
    --button-primary-text-color: #ffffff;
    --button-secondary-background-fill: #dfeaff;
    --button-secondary-background-fill-hover: #d1e1fa;
    --button-secondary-text-color: #22446c;
    --button-secondary-border-color: #bfd2ed;
    --color-accent: #2563eb;
    --color-accent-soft: #dbeafe;
    --checkbox-background-color-selected: #2563eb;
    --checkbox-border-color-focus: #2563eb;
    --shadow-drop: 0 2px 6px rgba(30, 64, 175, .1);
}
body.dark.ff-theme-dark {
    color-scheme: dark;
    --body-background-fill: #08172b;
    --background-fill-primary: #0d1d33;
    --background-fill-secondary: #132742;
    --background-fill-tertiary: #1c3659;
    --body-text-color: #e7f0ff;
    --body-text-color-subdued: #a6bbd7;
    --border-color-primary: #2b4568;
    --block-background-fill: #132742;
    --block-border-color: #2b4568;
    --input-background-fill: #10233c;
    --input-border-color: #355477;
    --input-border-color-focus: #60a5fa;
    --button-primary-background-fill: #2563eb;
    --button-primary-background-fill-hover: #2563eb;
    --button-primary-text-color: #ffffff;
    --button-secondary-background-fill: #1c3659;
    --button-secondary-background-fill-hover: #294b75;
    --button-secondary-text-color: #e7f0ff;
    --button-secondary-border-color: #355477;
    --color-accent: #60a5fa;
    --color-accent-soft: #1c3659;
    --shadow-drop: 0 3px 12px rgba(2, 8, 23, .4);
}
body.ff-theme-light,
body.dark.ff-theme-dark {
    background: var(--body-background-fill);
    color: var(--body-text-color);
}
.ff-top-controls {
    position: relative;
    align-items: center;
    justify-content: center !important;
    flex-wrap: wrap !important;
    gap: 10px 8px;
    margin-top: 44px !important;
}
.ff-ingest-open-button {
    flex: 0 0 auto !important;
    width: auto !important;
    position: absolute !important;
    top: 50%;
    right: 11%;
}
.ff-ingest-open-button button {
    width: auto !important;
    min-height: 34px;
    padding: 6px 12px !important;
    border-radius: 8px !important;
    font-size: .82rem;
    white-space: nowrap;
}
div.gr-group.ff-pipeline-card {
    box-sizing: border-box;
    width: calc(100% - 36px) !important;
    max-width: 760px !important;
    margin: 16px auto 0 !important;
    padding: 4px 16px 16px !important;
    border-radius: 12px;
}
.ff-pipeline-card-title h2 {
    margin-top: 0;
}
.ff-ingest-dialog-actions {
    align-items: center;
    justify-content: flex-end;
    gap: 20px;
    flex-wrap: wrap;
    margin-top: 16px;
}
.ff-ingest-dialog-button {
    flex: 0 0 auto !important;
    width: auto !important;
}
.ff-ingest-dialog-button button {
    width: auto !important;
    min-height: 34px;
    padding: 6px 12px !important;
    border-radius: 12px !important;
    font-size: .82rem;
}
.ff-ingest-dialog-actions button,
.ff-ingest-dialog-actions [role="button"] {
    border-radius: 8px !important;
    margin-left: 16px;
}
.ff-main-tabs .tabitem > .column {
    box-sizing: border-box;
    width: 100% !important;
    max-width: 1440px !important;
    margin-left: auto !important;
    margin-right: auto !important;
    padding: 0 18px !important;
}
.ff-main-tabs .tab-wrapper {
    box-sizing: border-box;
    width: 100%;
    max-width: 1440px;
    margin-left: auto;
    margin-right: auto;
}
.ff-main-tabs .tab-container {
    box-sizing: border-box;
    padding: 0 18px;
}
.ff-language-toggle,
.ff-theme-toggle {
    flex: 0 0 auto !important;
    width: fit-content !important;
    min-width: 0 !important;
    max-width: 100%;
    overflow: visible !important;
    border: 0 !important;
    padding: 0 !important;
    background: transparent !important;
}
.ff-language-toggle .wrap,
.ff-theme-toggle .wrap {
    display: flex !important;
    flex-direction: row !important;
    flex-wrap: nowrap !important;
    align-items: center;
    gap: 3px;
    width: fit-content;
    max-width: 100%;
    border: 1px solid var(--border-color-primary, #e2e8f0);
    border-radius: 12px;
    background: var(--background-fill-secondary, #eaf2ff);
    padding: 4px;
}
.ff-language-toggle .wrap label,
.ff-theme-toggle .wrap label {
    position: relative;
    display: flex;
    align-items: center;
    justify-content: center;
    flex: 1 1 0;
    min-width: 68px;
    margin: 0;
    padding: 6px 6px;
    border: 0 !important;
    border-radius: 8px;
    color: var(--color-accent, #2563eb);
    background: transparent !important;
    cursor: pointer;
    font-size: .82rem;
    text-align: center;
    white-space: nowrap;
    transition: color .15s ease, background-color .15s ease;
}
.ff-language-toggle .wrap label.selected,
.ff-theme-toggle .wrap label.selected {
    background: var(--background-fill-primary, #f4f8ff) !important;
    color: var(--body-text-color, #173354) !important;
    box-shadow: var(--shadow-drop, 0 1px 3px rgba(15, 23, 42, .1));
}
.ff-language-toggle .wrap label > span,
.ff-theme-toggle .wrap label > span {
    margin-left: 0 !important;
}
.ff-language-toggle .wrap label:focus-within,
.ff-theme-toggle .wrap label:focus-within {
    outline: 2px solid var(--color-accent, #2563eb);
    outline-offset: 2px;
}
.ff-language-toggle .wrap input,
.ff-theme-toggle .wrap input {
    position: absolute;
    width: 1px;
    height: 1px;
    margin: 0;
    opacity: 0;
}
div.gr-group.ff-doc-card {
    border: 1px solid var(--border-color-primary, #c5d7f0);
    border-radius: 20px;
    background: var(--background-fill-secondary, rgba(37, 99, 235, .04));
    padding: 20px;
    gap: 14px;
    box-shadow: var(--shadow-drop, 0 3px 12px rgba(30, 64, 175, .08));
}
div.gr-group.ff-doc-card .gr-group.ff-doc-card {
    width: 100%;
    min-width: 0;
    border: 0 !important;
    border-radius: 0 !important;
    background: transparent !important;
    padding: 0 !important;
    box-shadow: none !important;
}
.ff-doc-card .styler {
    background: transparent !important;
}
.ff-doc-title p {
    margin: 0;
    font-size: 1.15rem;
    font-weight: 700;
    color: var(--body-text-color, #173354);
}
.ff-doc-subtitle p {
    margin: -8px 0 0;
    font-size: .84rem;
    line-height: 1.5;
    color: var(--body-text-color-subdued, #5d7493);
}
.ff-doc-upload {
    width: 100% !important;
    min-width: 0 !important;
    overflow: visible !important;
    border: 0 !important;
    padding: 0 !important;
    background: transparent !important;
}
.ff-doc-upload [data-testid="block-label"] {
    display: none !important;
}
.ff-doc-upload .upload-container {
    display: flex !important;
    width: 100% !important;
    min-width: 0 !important;
    min-height: 148px;
    height: auto !important;
    align-items: center;
    justify-content: center;
    padding: 20px 16px !important;
    border: 1.5px dashed var(--body-text-color-subdued, #8098b8) !important;
    border-radius: 16px !important;
    background: var(--background-fill-primary, transparent) !important;
    color: var(--body-text-color, #173354) !important;
    transition: border-color .16s ease, background-color .16s ease,
        transform .16s ease;
}
.ff-doc-upload .upload-container:hover,
.ff-doc-upload .upload-container:focus-visible {
    border-color: var(--color-accent, #2563eb) !important;
    background: var(--background-fill-secondary, rgba(37, 99, 235, .04)) !important;
    transform: translateY(-1px);
}
.ff-doc-upload [data-testid="upload-text"] {
    display: flex !important;
    width: 100% !important;
    min-height: 0 !important;
    height: auto !important;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 8px;
    padding: 0 !important;
    border: 0 !important;
    background: transparent !important;
    box-shadow: none !important;
    color: var(--body-text-color, #173354) !important;
    font-size: .9rem;
    line-height: 1.4;
    text-align: center;
}
.ff-doc-upload [data-testid="upload-icon"] {
    display: flex;
    width: 30px !important;
    height: 30px !important;
    color: var(--color-accent, #2563eb);
}
.ff-doc-upload [data-testid="upload-icon"] svg {
    width: 24px !important;
    height: 24px !important;
}
.ff-doc-upload .or {
    color: var(--body-text-color-subdued, #5d7493);
    font-size: .75rem;
}
.ff-doc-file-row {
    align-items: center;
    gap: 8px;
}
.ff-doc-status p {
    margin: 0;
    font-size: .85rem;
    line-height: 1.4;
    color: var(--body-text-color-subdued, #5d7493);
}
.ff-doc-remove {
    min-width: 92px;
}
.ff-doc-help p {
    margin: 0;
    font-size: .78rem;
    line-height: 1.4;
    color: var(--body-text-color-subdued, #5d7493);
}
.ff-pipeline-title h2 {
    margin: 0 0 6px;
    font-size: 1.6rem;
}
.ff-pipeline-intro p,
.ff-pipeline-card-description p,
.ff-pipeline-settings-info p,
.ff-pipeline-status-description p {
    margin: 0;
    color: var(--body-text-color-subdued, #5d7493);
    line-height: 1.55;
}
.ff-pipeline-intro p {
    max-width: 760px;
    margin-bottom: 18px;
}
div.gr-group.ff-pipeline-card {
    border: 1px solid var(--border-color-primary, #c5d7f0);
    border-radius: 18px;
    background: var(--background-fill-secondary, rgba(37, 99, 235, .04));
    padding: 18px;
    gap: 12px;
    box-shadow: var(--shadow-drop, 0 3px 12px rgba(30, 64, 175, .06));
}
div.gr-group.ff-pipeline-card .gr-group.ff-pipeline-card {
    width: 100%;
    min-width: 0;
    border: 0 !important;
    border-radius: 0 !important;
    background: transparent !important;
    padding: 0 !important;
    box-shadow: none !important;
}
.ff-pipeline-card .styler {
    background: transparent !important;
}
.ff-pipeline-card-title h3,
.ff-pipeline-card-title p {
    margin: 0;
    font-size: 1.05rem;
    font-weight: 700;
    color: var(--body-text-color, #173354);
}
.ff-pipeline-settings-info p {
    font-size: .84rem;
}
.ff-pipeline-settings-fields {
    align-items: end;
}
.ff-pipeline-actions {
    gap: 14px;
}
.ff-pipeline-action-button button,
.ff-pipeline-confirm button {
    width: 100%;
    min-height: 44px;
    border-radius: 10px;
}
.ff-pipeline-warning {
    border-left: 3px solid var(--color-accent, #2563eb);
    border-radius: 8px;
    background: var(--background-fill-primary, rgba(127, 127, 127, .08));
    padding: 12px 14px;
}
.ff-pipeline-status-row {
    align-items: center;
}
.ff-pipeline-status-description p {
    font-size: .84rem;
}
.ff-pipeline-output {
    overflow-wrap: anywhere;
}
div.gr-group.ff-review-panel {
    margin-top: 20px;
    border: 1px solid var(--border-color-primary, #c5d7f0);
    border-top: 3px solid var(--color-accent, #2563eb);
    border-radius: 18px;
    background: var(--background-fill-secondary, #eaf2ff);
    padding: 22px;
    gap: 16px;
    box-shadow: var(--shadow-drop, 0 3px 12px rgba(30, 64, 175, .08));
}
div.gr-group.ff-review-panel .styler {
    background: transparent !important;
}
.ff-review-heading {
    align-items: flex-start;
    gap: 14px;
}
.ff-review-title h2 {
    margin: 0 0 5px;
    font-size: 1.35rem;
    color: var(--body-text-color, #173354);
}
.ff-review-intro p {
    margin: 0;
    color: var(--body-text-color-subdued, #5d7493);
    font-size: .88rem;
    line-height: 1.5;
}
.ff-review-progress {
    flex: 0 0 auto;
    border: 1px solid var(--border-color-primary, #c5d7f0);
    border-radius: 999px;
    background: var(--background-fill-primary, #f4f8ff);
    padding: 7px 12px;
    color: var(--color-accent, #2563eb);
    font-size: .82rem;
    font-weight: 700;
    white-space: nowrap;
}
.ff-review-progress p {
    margin: 0;
}
.ff-review-opportunity,
.ff-review-rationale {
    width: 100%;
}
.ff-review-actions fieldset {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    border: 0;
    padding: 0;
}
.ff-review-actions fieldset label {
    min-width: 112px;
    border: 1px solid var(--border-color-primary, #c5d7f0) !important;
    border-radius: 10px !important;
    background: var(--background-fill-primary, #f4f8ff) !important;
    padding: 10px 14px !important;
    transition: border-color .15s ease, transform .15s ease;
}
.ff-review-actions fieldset label:has(input:checked) {
    border-color: var(--color-accent, #2563eb) !important;
    box-shadow: 0 0 0 2px var(--color-accent-soft, #dbeafe);
}
.ff-review-actions fieldset label:hover {
    transform: translateY(-1px);
}
.ff-review-actions input:focus-visible {
    outline: 2px solid var(--color-accent, #2563eb);
    outline-offset: 3px;
}
.ff-review-buttons {
    align-items: center;
    gap: 10px;
}
.ff-review-buttons button {
    min-height: 44px;
    border-radius: 10px;
}
.ff-review-report {
    overflow-wrap: anywhere;
    border-top: 1px solid var(--border-color-primary, #c5d7f0);
    padding-top: 12px;
}
.ff-footer {
    width: 100%;
    max-width: 900px;
    margin: 24px auto 0 !important;
    text-align: center;
}
.ff-footer p {
    margin: 0;
    font-size: .78rem;
    line-height: 1.5;
    color: var(--body-text-color-subdued, #5d7493);
    text-align: center;
}
@media (max-width: 800px) {
    .ff-ingest-open-button {
        position: static !important;
        transform: none;
        margin: 0 auto !important;
    }
}
@media (max-width: 640px) {
    div.gr-group.ff-pipeline-card {
        width: calc(100% - 24px) !important;
        margin-top: 12px !important;
        padding: 4px 12px 12px !important;
    }
    .ff-ingest-dialog-actions {
        justify-content: flex-end;
        gap: 16px;
    }
    .ff-ingest-dialog-button {
        flex: 0 1 auto !important;
    }
    .ff-ingest-dialog-actions button,
    .ff-ingest-dialog-actions [role="button"] {
        width: auto !important;
    }
    div.gr-group.ff-review-panel {
        padding: 16px;
    }
    .ff-review-heading {
        flex-direction: column;
    }
    .ff-review-progress {
        align-self: flex-start;
    }
    .ff-review-actions fieldset label {
        flex: 1 1 100%;
    }
    .ff-review-buttons {
        flex-direction: column;
    }
    .ff-review-buttons button {
        width: 100%;
    }
}
"""
