<script lang="ts">
	import { enhance, type SubmitFunction } from '$app/forms';
	import { untrack } from 'svelte';
	import WorkspaceHeader from '#lib/WorkspaceHeader.svelte';
	import type { PageProps } from './$types';

	let { data, form }: PageProps = $props();
	let sourceText = $state(untrack(() => (form && 'source_text' in form ? form.source_text : '') ?? ''));
	type SubmissionKind = 'email' | 'pdf';
	let processing = $state<SubmissionKind | null>(null);
	let submissionError = $state('');
	let pdfFiles = $state<FileList>();
	const selectedPdf = $derived(pdfFiles?.item(0));
	const characterCount = $derived(new Intl.NumberFormat('en-GB').format(sourceText.length));
	const enhanceIngestion = (kind: SubmissionKind): SubmitFunction => ({ cancel }) => {
		if (processing) {
			cancel();
			return;
		}
		processing = kind;
		submissionError = '';
		form = null;

		return async ({ result, update }) => {
			const succeeded = result.type === 'success' && result.data?.success === true;
			try {
				if (result.type === 'error') {
					submissionError = 'Unable to submit the order. Please try again.';
					return;
				}
				if (succeeded && kind === 'email') sourceText = '';
				if (succeeded && kind === 'pdf') pdfFiles = undefined;
				await update({
					reset: succeeded && kind === 'pdf',
					refreshAll: succeeded || result.type === 'failure'
				});
			} catch {
				submissionError = succeeded
					? 'Order saved, but the page could not refresh. Reload the page.'
					: 'Unable to submit the order. Please try again.';
			} finally {
				processing = null;
			}
		};
	};

</script>

<svelte:head>
	<title>Submit an order | Automated Orders</title>
</svelte:head>

{#snippet icon(kind: 'email' | 'pdf' | 'upload' | 'arrow' | 'check')}
	<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
		{#if kind === 'email'}
			<rect x="3" y="5" width="18" height="14" rx="3" />
			<path d="m4 7 8 6 8-6" />
		{:else if kind === 'pdf'}
			<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9Z" />
			<path d="M14 3v6h6M8 13h8M8 17h5" />
		{:else if kind === 'upload'}
			<path d="M12 16V4m-4 4 4-4 4 4M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3" />
		{:else if kind === 'arrow'}
			<path d="M5 12h14m-5-5 5 5-5 5" />
		{:else if kind === 'check'}
			<path d="m5 12 4 4L19 6" />
		{/if}
	</svg>
{/snippet}

{#snippet feedback()}
	{#if form && 'success' in form && form.success}
		<div class="notice" class:notice-review={form.review_reasons.length > 0} role="status">
			<p>{form.message}</p>
			{#if form.review_reasons.length > 0}
				<ul>
					{#each form.review_reasons as reason}
						<li>{reason}</li>
					{/each}
				</ul>
			{/if}
			<a href="/dashboard">View orders <span aria-hidden="true">→</span></a>
		</div>
	{:else if form?.message || submissionError}
		<p class="notice notice-error" role="alert">{submissionError || form?.message}</p>
	{/if}
{/snippet}

<WorkspaceHeader email={data.email} />

<main class="workspace" aria-labelledby="submission-heading">
	<div class="page-heading">
		<p class="eyebrow">Order intake</p>
		<h1 id="submission-heading">A new order starts here.</h1>
		<p>Paste an email or upload a PDF. We’ll take care of the order details.</p>
	</div>
	<p class="visually-hidden" role="status">
		{#if processing === 'pdf'}Processing PDF...
		{:else if processing === 'email'}Processing email...
		{/if}
	</p>
	<div class="intake-layout">
		<section class="intake" aria-label="Submit an order">
			{@render feedback()}
			<form
				class="panel ingestion-form"
				method="POST"
				action="?/ingest"
				use:enhance={enhanceIngestion('email')}
				aria-labelledby="email-submission-heading"
				aria-busy={processing === 'email'}
			>
				<div class="card-heading">
					<span class="source-icon">{@render icon('email')}</span>
					<div>
						<h2 id="email-submission-heading">Paste an email</h2>
						<p class="detail">Straight from your inbox. No reformatting needed.</p>
					</div>
				</div>
				<div class="email-editor">
					<div class="field-heading">
						<label for="source-text">Purchase-order email</label>
						<span class="character-count" aria-hidden="true">{characterCount} / 20,000</span>
					</div>
					<p class="visually-hidden" id="source-help">Paste a purchase-order email, up to 20,000 characters.</p>
					<textarea
						class="field-control"
						id="source-text"
						name="source_text"
						bind:value={sourceText}
						rows="6"
						maxlength="20000"
						placeholder="Paste the email here…&#10;&#10;Include the customer, order number and requested items with quantities."
						required
						readonly={processing !== null}
						aria-describedby="source-help"
					></textarea>
				</div>
				<div class="form-footer">
					<p class="detail">One email, one order.</p>
					<button class="button" type="submit" disabled={processing !== null}>
						{#if processing === 'email'}
							<span class="spinner" aria-hidden="true"></span> Processing email...
						{:else}
							Process email {@render icon('arrow')}
						{/if}
					</button>
				</div>
			</form>

			<div class="source-divider"><span>or use a document</span></div>

			<form
				class="panel ingestion-form"
				method="POST"
				enctype="multipart/form-data"
				action="?/ingestPdf"
				use:enhance={enhanceIngestion('pdf')}
				aria-labelledby="pdf-submission-heading"
				aria-busy={processing === 'pdf'}
			>
				<div class="card-heading">
					<span class="source-icon">{@render icon('pdf')}</span>
					<div>
						<h2 id="pdf-submission-heading">Upload a PDF</h2>
						<p class="detail">Have a purchase-order document? Add it here.</p>
					</div>
				</div>
				<div class="file-picker" class:has-file={!!selectedPdf} class:is-disabled={processing !== null}>
					<span class="upload-icon">{@render icon(selectedPdf ? 'pdf' : 'upload')}</span>
					<div class="file-copy">
						<label for="pdf-file">{selectedPdf ? selectedPdf.name : 'Choose a purchase-order PDF'}</label>
						<p class="detail">
							{#if selectedPdf}
								{new Intl.NumberFormat('en-GB', { maximumFractionDigits: 1 }).format(selectedPdf.size / 1024)} KiB · Click to change file
							{:else}
								Select a file from your device
							{/if}
						</p>
					</div>
					<span class="browse-label" aria-hidden="true">{selectedPdf ? 'Change file' : 'Browse files'}</span>
					<input
						id="pdf-file"
						type="file"
						name="file"
						bind:files={pdfFiles}
						accept=".pdf,application/pdf"
						required
						disabled={processing !== null}
						aria-describedby="pdf-help"
					/>
				</div>
				<div class="form-footer">
					<p class="detail" id="pdf-help">Text-based PDF · Up to 5 MiB · 10 pages</p>
					<button class="button" type="submit" disabled={processing !== null}>
						{#if processing === 'pdf'}
							<span class="spinner" aria-hidden="true"></span> Processing PDF...
						{:else}
							Process PDF {@render icon('arrow')}
						{/if}
					</button>
				</div>
			</form>
		</section>

		<aside class="intake-guide" aria-label="Order submission guide">
			<section class="tips" aria-labelledby="tips-heading">
				<h2 id="tips-heading">A little detail goes a long way</h2>
				<p class="detail">For the best results, include:</p>
				<ul>
					<li>{@render icon('check')} Customer name and address</li>
					<li>{@render icon('check')} Order number and date</li>
					<li>{@render icon('check')} Item descriptions and quantities</li>
				</ul>
				<p class="scan-note">Using a scanned PDF? Run OCR first so its text can be read.</p>
			</section>
		</aside>
	</div>
</main>

<style>
	.workspace { width: min(100% - 2 * clamp(1rem, 3.5vw, 3rem), 76rem); margin-inline: auto; padding-block: clamp(1.75rem, 4vw, 3rem); }
	.page-heading { margin-bottom: 1.75rem; }
	.eyebrow { color: var(--accent); font-size: 0.6875rem; font-weight: 750; letter-spacing: 0.13em; text-transform: uppercase; }
	h1 { margin-top: 0.5rem; font-size: clamp(1.875rem, 4vw, 2.75rem); line-height: 1.15; letter-spacing: -0.055em; }
	.page-heading > p:last-child { margin-top: 0.625rem; color: var(--muted); font-size: 0.9375rem; }
	h2 { font-size: 1.125rem; letter-spacing: -0.025em; }
	.intake-layout { display: grid; grid-template-columns: minmax(0, 1fr) 21rem; gap: 1.5rem; align-items: start; }
	.intake, .intake-guide { min-width: 0; }
	.panel { padding: clamp(1.125rem, 2.5vw, 1.75rem); border: 1px solid var(--line); border-radius: var(--radius); background: var(--paper); box-shadow: 0 3px 12px #17262003; }
	.ingestion-form { display: grid; gap: 1.25rem; }
	.card-heading { display: flex; align-items: center; gap: 0.875rem; }
	.card-heading .detail { margin-top: 0.1875rem; }
	.source-icon { display: grid; place-items: center; width: 2.75rem; height: 2.75rem; flex: none; border: 1px solid #d6e8d8; border-radius: 0.75rem; color: var(--accent); background: #f0f7ef; }
	.detail { font-size: 0.8125rem; color: var(--muted); overflow-wrap: anywhere; }
	.field-heading { display: flex; align-items: baseline; justify-content: space-between; gap: 0.75rem; margin-bottom: 0.5rem; }
	.field-heading label { font-size: 0.8125rem; font-weight: 650; }
	.character-count { color: var(--muted); font-size: 0.6875rem; font-variant-numeric: tabular-nums; white-space: nowrap; }
	textarea { display: block; min-height: 10rem; padding: 0.875rem 1rem; resize: vertical; font-size: 0.875rem; line-height: 1.65; background: #fcfdfb; border-color: var(--line); }
	textarea::placeholder { color: #748176; opacity: 1; }
	textarea:focus { background: var(--paper); }
	.form-footer { display: flex; align-items: center; justify-content: space-between; gap: 1rem; }
	.form-footer > .detail { font-size: 0.75rem; }
	.button { gap: 0.625rem; flex: none; }
	.button :global(svg) { width: 1.125rem; height: 1.125rem; }
	.source-divider { display: flex; align-items: center; gap: 0.875rem; margin: 0.875rem 0; color: var(--muted); font-size: 0.6875rem; }
	.source-divider::before, .source-divider::after { content: ''; height: 1px; flex: 1; background: var(--line); }
	.file-picker { position: relative; display: flex; align-items: center; gap: 0.875rem; padding: 1.25rem; border: 1px dashed #aebfaf; border-radius: 0.625rem; background: #f9fbf7; transition: background-color 140ms ease, border-color 140ms ease; }
	.file-picker:hover:not(.is-disabled), .file-picker:focus-within { border-color: var(--accent); background: var(--accent-pale); }
	.file-picker:focus-within { outline: 2px solid var(--accent); outline-offset: 3px; }
	.file-picker.has-file { border-style: solid; border-color: #9cbd9f; background: #f0f7ef; }
	.file-picker.is-disabled { opacity: 0.65; }
	.file-picker input { position: absolute; inset: 0; width: 100%; height: 100%; opacity: 0; cursor: pointer; }
	.file-picker input:disabled { cursor: wait; }
	.upload-icon { display: grid; place-items: center; flex: none; color: var(--accent); }
	.file-copy { min-width: 0; flex: 1; }
	.file-copy label { display: block; font-size: 0.8125rem; font-weight: 650; overflow-wrap: anywhere; }
	.file-copy .detail { margin-top: 0.25rem; font-size: 0.75rem; }
	.browse-label { flex: none; padding: 0.375rem 0.625rem; border: 1px solid var(--line); border-radius: 0.375rem; background: var(--paper); color: var(--accent-dark); font-size: 0.75rem; font-weight: 650; }
	.tips { padding: 0 0.5rem; }
	.tips h2 { margin-bottom: 0.375rem; font-size: 0.875rem; letter-spacing: -0.015em; }
	.tips ul { display: grid; gap: 0.5rem; margin: 0.875rem 0 1.125rem; padding: 0; list-style: none; }
	.tips li { display: flex; align-items: flex-start; gap: 0.5rem; color: var(--muted); font-size: 0.75rem; }
	.tips li :global(svg) { width: 1rem; height: 1rem; flex: none; margin-top: 0.0625rem; color: var(--accent); }
	.scan-note { padding-top: 0.875rem; border-top: 1px solid var(--line); color: var(--muted); font-size: 0.75rem; line-height: 1.65; }
	.notice { margin-bottom: 1rem; padding: 0.875rem 1rem; border: 1px solid var(--line); border-radius: 0.625rem; background: var(--accent-pale); color: var(--accent-dark); font-size: 0.875rem; }
	.notice-review { background: var(--warning-pale); color: var(--warning); }
	.notice-error { background: var(--danger-pale); color: var(--danger); }
	.notice ul { margin-block: 0.375rem 0; padding-inline-start: 1.125rem; }
	.notice a { display: inline-block; margin-top: 0.5rem; color: inherit; font-size: 0.8125rem; font-weight: 650; text-underline-offset: 0.2em; }
	.spinner { width: 1rem; height: 1rem; border: 2px solid #ffffff55; border-top-color: #fff; border-radius: 50%; animation: spin 0.8s linear infinite; }
	@keyframes spin { to { transform: rotate(360deg); } }
	@media (prefers-reduced-motion: reduce) { .spinner { animation: none; border-style: dotted; } }
	@media (max-width: 64rem) { .intake-layout { grid-template-columns: minmax(0, 1fr) 18rem; gap: 1.125rem; } .browse-label { display: none; } }
	@media (max-width: 52rem) { .intake-layout { grid-template-columns: minmax(0, 1fr); } .tips { padding-top: 1rem; } }
	@media (max-width: 35rem) { .page-heading { margin-bottom: 1.375rem; } .form-footer { align-items: stretch; flex-direction: column; gap: 0.75rem; } .form-footer .button { width: 100%; } .field-heading { flex-wrap: wrap; gap: 0.25rem; } .card-heading { align-items: flex-start; gap: 0.75rem; } .card-heading .detail { font-size: 0.75rem; } .file-picker { padding: 1rem; } .tips { padding: 1.375rem 0.5rem; } }
</style>
