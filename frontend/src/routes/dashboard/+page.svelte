<script lang="ts">
	import { enhance, type SubmitFunction } from '$app/forms';
	import { untrack } from 'svelte';
	import type { PageProps } from './$types';

	let { data, form }: PageProps = $props();
	let sourceText = $state(untrack(() => form && 'source_text' in form ? form.source_text : ''));
	type SubmissionKind = 'email' | 'pdf' | 'demo';
	let processing = $state<SubmissionKind | null>(null);
	let submissionError = $state('');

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
				await update({
					reset: succeeded && kind === 'pdf',
					refreshAll: succeeded || (kind !== 'demo' && result.type === 'failure')
				});
			} catch {
				submissionError = succeeded
					? 'Order saved, but the dashboard could not refresh. Reload the page.'
					: 'Unable to submit the order. Please try again.';
			} finally {
				processing = null;
			}
		};
	};

	const countFormatter = new Intl.NumberFormat('en-GB');
	const percentFormatter = new Intl.NumberFormat('en-GB', {
		style: 'percent',
		maximumFractionDigits: 1
	});
	const knownSourceOrders = $derived((data.kpis?.email_orders ?? 0) + (data.kpis?.pdf_orders ?? 0));

	function formatWait(seconds: number): string {
		if (seconds < 60) return 'less than a minute';
		const unit = seconds >= 86_400 ? 'day' : seconds >= 3_600 ? 'hour' : 'minute';
		const secondsPerUnit = { day: 86_400, hour: 3_600, minute: 60 };
		return new Intl.NumberFormat('en-GB', { style: 'unit', unit, unitDisplay: 'long' })
			.format(Math.floor(seconds / secondsPerUnit[unit]));
	}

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

		<h2 id="kpi-heading">Order metrics</h2>
		{#if data.kpis}
			{@const kpis = data.kpis}
			<div class="kpi-grid" role="group" aria-labelledby="kpi-heading">
				<article class="kpi">
					<h3>Orders submitted today</h3>
					<p class="kpi-value">{countFormatter.format(kpis.orders_today)}</p>
					<p class="kpi-detail">Berlin time</p>
				</article>
				<article class="kpi">
					<h3>Needs review</h3>
					<p class="kpi-value">{countFormatter.format(kpis.needs_review)}</p>
				</article>
				<article class="kpi">
					<h3>Awaiting review over 24 hours</h3>
					<p class="kpi-value">{countFormatter.format(kpis.awaiting_review_over_24_hours)}</p>
					{#if kpis.oldest_awaiting_review}
						{@const oldest = kpis.oldest_awaiting_review}
						<p class="kpi-detail">Oldest: {oldest.order_number?.trim() || 'No order number'} · waiting {formatWait(oldest.wait_seconds)}</p>
					{:else}
						<p class="kpi-detail">No orders awaiting review</p>
					{/if}
				</article>
				<article class="kpi">
					<h3>Possible duplicate orders</h3>
					<p class="kpi-value">{countFormatter.format(kpis.possible_duplicate_groups)}</p>
					<p class="kpi-detail">Groups with the same customer and order number</p>
				</article>
				<article class="kpi">
					<h3>Total orders saved</h3>
					<p class="kpi-value">{countFormatter.format(kpis.total_orders)}</p>
				</article>
				<article class="kpi">
					<h3>Employees who submitted an order</h3>
					<p class="kpi-value">{countFormatter.format(kpis.submitting_employees_30d)}</p>
					<p class="kpi-detail">Last 30 days</p>
				</article>
				<article class="kpi">
					<h3>Successful extraction rate</h3>
					{#if kpis.extraction_attempts > 0}
						<p class="kpi-value">{percentFormatter.format(kpis.successful_extractions / kpis.extraction_attempts)}</p>
						<p class="kpi-detail">{countFormatter.format(kpis.successful_extractions)} of {countFormatter.format(kpis.extraction_attempts)} recorded attempts</p>
					{:else}
						<p class="kpi-detail">No extraction attempts recorded yet</p>
					{/if}
				</article>
				<article class="kpi">
					<h3>Email vs. PDF</h3>
					{#if knownSourceOrders > 0}
						<dl class="kpi-sources">
							<dt>Email</dt>
							<dd>{percentFormatter.format(kpis.email_orders / knownSourceOrders)} ({countFormatter.format(kpis.email_orders)})</dd>
							<dt>PDF</dt>
							<dd>{percentFormatter.format(kpis.pdf_orders / knownSourceOrders)} ({countFormatter.format(kpis.pdf_orders)})</dd>
						</dl>
					{:else}
						<p class="kpi-detail">No order sources recorded yet</p>
					{/if}
					{#if kpis.unknown_source_orders > 0}
						<p class="kpi-detail">Unknown source: {countFormatter.format(kpis.unknown_source_orders)}</p>
					{/if}
				</article>
			</div>
		{:else}
			<p>Order metrics are temporarily unavailable.</p>
		{/if}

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
		<form method="POST" action="?/createDemo" use:enhance={enhanceIngestion('demo')} aria-busy={processing === 'demo'}>
			<button type="submit" disabled={processing !== null}>
				{processing === 'demo' ? 'Creating demo order...' : 'Create demo order'}
			</button>
		</form>
		{#if processing}
			<p class="feedback" role="status">{processing === 'demo' ? 'Creating demo order...' : processing === 'pdf' ? 'Processing PDF...' : 'Processing email...'}</p>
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

	.kpi-grid {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr));
		gap: 0.75rem;
	}

	.kpi {
		padding: 1rem;
		border: 1px solid #d1d5db;
		border-radius: 0.375rem;
		background: #f9fafb;
	}

	.kpi h3 {
		margin: 0 0 0.375rem;
		font-size: 0.875rem;
		font-weight: 600;
	}

	.kpi-value {
		font-size: 1.75rem;
		font-weight: 700;
		font-variant-numeric: tabular-nums;
	}

	.kpi-detail {
		color: #4b5563;
		font-size: 0.875rem;
	}

	.kpi-sources {
		display: grid;
		grid-template-columns: auto 1fr;
		gap: 0.25rem 0.75rem;
		margin: 0 0 0.25rem;
		font-variant-numeric: tabular-nums;
	}

	.kpi-sources dd {
		margin: 0;
		font-weight: 600;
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
