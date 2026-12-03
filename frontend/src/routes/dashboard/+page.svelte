<script lang="ts">
	import { enhance, type SubmitFunction } from '$app/forms';
	import { untrack } from 'svelte';
	import type { PageProps } from './$types';

	let { data, form }: PageProps = $props();
	let sourceText = $state(untrack(() => form && 'source_text' in form ? form.source_text : ''));
	let processing = $state<'email' | 'pdf' | null>(null);
	let submissionError = $state('');

	const enhanceIngestion = (kind: 'email' | 'pdf'): SubmitFunction => ({ cancel }) => {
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
				await update({ reset: succeeded && kind === 'pdf', refreshAll: succeeded });
			} catch {
				submissionError = succeeded
					? 'Order saved, but the dashboard could not refresh. Reload the page.'
					: 'Unable to submit the order. Please try again.';
			} finally {
				processing = null;
			}
		};
	};

	const dateTimeFormatter = new Intl.DateTimeFormat('en-GB', {
		dateStyle: 'medium',
		timeStyle: 'short',
		timeZone: 'UTC'
	});
</script>

<svelte:head>
	<title>Dashboard | Automated Orders</title>
</svelte:head>

<main>
	<section aria-labelledby="dashboard-heading">
		<h1 id="dashboard-heading">Dashboard</h1>
		<p>Signed in as {data.email}</p>
		{#if form && 'success' in form && form.success}
			<div class="feedback" role="status">
				<p>{form.message}</p>
				{#if form.review_reasons.length > 0}
					<p>Review needed:</p>
					<ul>
						{#each form.review_reasons as reason}
						<li>{reason}</li>
						{/each}
					</ul>
				{/if}
			</div>
		{:else if form?.message}
			<p role="alert">{form.message}</p>
		{/if}
		<form method="POST" action="?/signout">
			<button type="submit">Sign out</button>
		</form>

		<h2 id="submission-heading">Submit email</h2>
		<form
			class="ingestion-form"
			method="POST"
			action="?/ingest"
			use:enhance={enhanceIngestion('email')}
			aria-labelledby="submission-heading"
			aria-busy={processing === 'email'}
		>
			<label for="source-text">Email text</label>
			<p id="source-help">Paste a purchase-order email, up to 20,000 characters.</p>
			<textarea
				id="source-text"
				name="source_text"
				bind:value={sourceText}
				rows="10"
				maxlength="20000"
				required
				readonly={processing !== null}
				aria-describedby="source-help"
			></textarea>
			<button type="submit" disabled={processing !== null}>
				{processing === 'email' ? 'Processing...' : 'Process order'}
			</button>
		</form>

		<h2 id="pdf-submission-heading">Upload PDF</h2>
		<form
			class="ingestion-form"
			method="POST"
			enctype="multipart/form-data"
			action="?/ingestPdf"
			use:enhance={enhanceIngestion('pdf')}
			aria-labelledby="pdf-submission-heading"
			aria-busy={processing === 'pdf'}
		>
			<label for="pdf-file">PDF document</label>
			<p id="pdf-help">Text-based PDFs only. Maximum 5 MiB and 10 pages. Scanned PDFs need OCR.</p>
			<input
				id="pdf-file"
				type="file"
				name="file"
				accept=".pdf,application/pdf"
				required
				disabled={processing !== null}
				aria-describedby="pdf-help"
			/>
			<button type="submit" disabled={processing !== null}>
				{processing === 'pdf' ? 'Processing...' : 'Process PDF'}
			</button>
		</form>
		{#if processing}
			<p class="feedback" role="status">{processing === 'pdf' ? 'Processing PDF...' : 'Processing email...'}</p>
		{/if}
		{#if submissionError}
			<p role="alert">{submissionError}</p>
		{/if}

		<h2 id="orders-heading">Orders</h2>
		{#if data.orders.length === 0}
			<p>No orders yet.</p>
		{:else}
			<!-- svelte-ignore a11y_no_noninteractive_tabindex (Keyboard focus enables horizontal table scrolling.) -->
			<div class="table-container" role="region" aria-labelledby="orders-heading" tabindex="0">
				<table aria-labelledby="orders-heading">
					<thead>
						<tr>
							<th scope="col">Order number</th>
							<th scope="col">Customer</th>
							<th scope="col">Order date</th>
							<th scope="col">Status</th>
							<th scope="col">Created at</th>
						</tr>
					</thead>
					<tbody>
						{#each data.orders as order}
							<tr>
								<td>{order.order_number?.trim() || 'Not provided'}</td>
								<td>{order.customer_name?.trim() || 'Not provided'}</td>
								<td>
									{#if order.order_date}
										<time datetime={order.order_date}>{order.order_date}</time>
									{:else}
										Not provided
									{/if}
								</td>
								<td>{order.status.replaceAll('_', ' ')}</td>
								<td>
									<time datetime={order.created_at}>
										{dateTimeFormatter.format(new Date(order.created_at))} UTC
									</time>
								</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		{/if}
	</section>
</main>

<style>
	:global(body) {
		margin: 0;
	}

	main {
		box-sizing: border-box;
		display: grid;
		min-height: 100svh;
		place-items: center;
		padding: 1.5rem;
		background: #f3f4f6;
		color: #111827;
		font-family: system-ui, sans-serif;
		font-size: 1rem;
		line-height: 1.5;
	}

	section {
		box-sizing: border-box;
		width: 100%;
		min-width: 0;
		max-width: 72rem;
		padding: clamp(1.25rem, 5vw, 2rem);
		border: 1px solid #d1d5db;
		border-radius: 0.75rem;
		background: #fff;
	}

	h1 {
		margin: 0 0 1.5rem;
		font-size: 2rem;
		line-height: 1.2;
	}

	p {
		margin: 0;
		overflow-wrap: anywhere;
	}

	h2 {
		margin: 2rem 0 1rem;
		font-size: 1.5rem;
	}

	.table-container {
		overflow-x: auto;
		border: 1px solid #d1d5db;
		border-radius: 0.375rem;
	}

	table {
		width: 100%;
		min-width: 42rem;
		border-collapse: collapse;
		text-align: left;
	}

	th,
	td {
		padding: 0.75rem;
		border-bottom: 1px solid #d1d5db;
		vertical-align: top;
		overflow-wrap: anywhere;
	}

	th {
		background: #f9fafb;
	}

	tbody tr:last-child td {
		border-bottom: 0;
	}

	time {
		white-space: nowrap;
	}

	p[role='alert'],
	.feedback,
	form {
		margin-top: 1.25rem;
	}

	.ingestion-form {
		display: grid;
		gap: 0.75rem;
		justify-items: start;
	}

	label {
		font-weight: 600;
	}

	#source-help,
	#pdf-help {
		color: #4b5563;
		font-size: 0.875rem;
	}

	input[type='file'] {
		box-sizing: border-box;
		width: 100%;
		min-width: 0;
		padding: 0.75rem;
		border: 1px solid #6b7280;
		border-radius: 0.375rem;
		font: inherit;
	}

	textarea {
		box-sizing: border-box;
		width: 100%;
		min-width: 0;
		padding: 0.75rem;
		border: 1px solid #6b7280;
		border-radius: 0.375rem;
		background: #fff;
		color: #111827;
		font: inherit;
		resize: vertical;
	}

	button {
		min-height: 2.75rem;
		padding: 0.75rem 1.25rem;
		border: 1px solid #1d4ed8;
		border-radius: 0.375rem;
		background: #1d4ed8;
		color: #fff;
		font: inherit;
		font-weight: 600;
		cursor: pointer;
	}

	button:hover:not(:disabled) {
		background: #1e40af;
	}

	button:disabled {
		opacity: 0.65;
		cursor: wait;
	}

	button:focus-visible,
	input:focus-visible,
	textarea:focus-visible,
	.table-container:focus-visible {
		outline: 3px solid #1d4ed8;
		outline-offset: 3px;
	}
</style>
