<script lang="ts">
	import { enhance, type SubmitFunction } from '$app/forms';
	import { untrack } from 'svelte';
	import Brand from '#lib/Brand.svelte';
	import OrderTrend from '#lib/OrderTrend.svelte';
	import type { PageProps } from './$types';

	let { data, form }: PageProps = $props();
	let sourceText = $state(untrack(() => form && 'source_text' in form ? form.source_text : ''));
	type SubmissionKind = 'email' | 'pdf' | 'demo';
	let processing = $state<SubmissionKind | null>(null);
	let submissionError = $state('');
	let lastSubmission = $state<SubmissionKind | null>(null);
	const intakeFeedback = $derived(submissionError
		? lastSubmission === 'email' || lastSubmission === 'pdf'
		: form && 'action' in form && (form.action === 'ingest' || form.action === 'ingestPdf'));

	const enhanceIngestion = (kind: SubmissionKind): SubmitFunction => ({ cancel }) => {
		if (processing) {
			cancel();
			return;
		}
		processing = kind;
		lastSubmission = kind;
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

	const statusLabels = {
		pending: 'Pending',
		processing: 'Processing',
		needs_review: 'Needs review',
		completed: 'Completed',
		failed: 'Failed'
	};
</script>

<svelte:head>
	<title>Dashboard | Automated Orders</title>
</svelte:head>

{#snippet feedback()}
	{#if form && 'success' in form && form.success}
		<div class="notice" class:notice-intake={intakeFeedback} class:notice-review={form.review_reasons.length > 0} role="status">
			<p>{form.message}</p>
			{#if form.review_reasons.length > 0}
				<ul>
					{#each form.review_reasons as reason}
						<li>{reason}</li>
					{/each}
				</ul>
			{/if}
		</div>
	{:else if form?.message || submissionError}
		<p class="notice notice-error" class:notice-intake={intakeFeedback} role="alert">{submissionError || form?.message}</p>
	{/if}
{/snippet}

<header class="topbar">
	<div class="topbar-inner">
		<Brand />
		<div class="account">
			{#if data.email}<span>{data.email}</span>{/if}
			<form method="POST" action="?/signout">
				<button class="button button--quiet" type="submit">Sign out</button>
			</form>
		</div>
	</div>
</header>

<main class="workspace" aria-labelledby="dashboard-heading">
	<div class="page-heading">
		<h1 id="dashboard-heading">Orders dashboard</h1>
		<div class="page-actions">
			<form method="POST" action="?/createDemo" use:enhance={enhanceIngestion('demo')} aria-busy={processing === 'demo'}>
				<button class="button button--quiet" type="submit" disabled={processing !== null}>
					{processing === 'demo' ? 'Creating demo order...' : 'Create demo order'}
				</button>
			</form>
			<a class="button" href="#submission-heading">Submit an order</a>
		</div>
	</div>

	<p class="visually-hidden" role="status">
		{#if processing === 'demo'}Creating demo order...
		{:else if processing === 'pdf'}Processing PDF...
		{:else if processing === 'email'}Processing email...
		{/if}
	</p>

	{#if !intakeFeedback}{@render feedback()}{/if}

	{#if data.kpis}
		{@const kpis = data.kpis}
		<section class="summary" aria-label="Order metrics">
			<article class="metric">
				<h2>Orders submitted today</h2>
				<p class="metric-number">{countFormatter.format(kpis.orders_today)}</p>
				<p class="detail">Berlin time</p>
			</article>
			<article class="metric">
				<h2>Total orders saved</h2>
				<p class="metric-number">{countFormatter.format(kpis.total_orders)}</p>
			</article>
			<article class="metric" class:review-active={kpis.needs_review > 0}>
				<h2>Needs review</h2>
				<p class="metric-number">{countFormatter.format(kpis.needs_review)}</p>
			</article>
			<article class="metric">
				<h2>Successful extraction rate</h2>
				{#if kpis.extraction_attempts > 0}
					<p class="metric-number">{percentFormatter.format(kpis.successful_extractions / kpis.extraction_attempts)}</p>
					<p class="detail">{countFormatter.format(kpis.successful_extractions)} of {countFormatter.format(kpis.extraction_attempts)} recorded attempts</p>
				{:else}
					<p class="detail">No extraction attempts recorded yet.</p>
				{/if}
			</article>
		</section>
	{:else}
		<p class="notice" role="status">Order metrics are temporarily unavailable.</p>
	{/if}

	<div class="overview" class:has-metrics={data.kpis !== null}>
		<OrderTrend days={data.orderTrend} />
		{#if data.kpis}
			{@const kpis = data.kpis}
			<section class="panel operations" aria-labelledby="operations-heading">
				<h2 id="operations-heading">Order activity</h2>
				<dl>
					<div>
						<dt>Awaiting review over 24 hours</dt>
						<dd>{countFormatter.format(kpis.awaiting_review_over_24_hours)}</dd>
						{#if kpis.oldest_awaiting_review}
							{@const oldest = kpis.oldest_awaiting_review}
							<dd class="detail activity-note">Oldest: {oldest.order_number?.trim() || 'No order number'} · waiting {formatWait(oldest.wait_seconds)}</dd>
						{/if}
					</div>
					<div>
						<dt>Possible duplicate orders</dt>
						<dd>{countFormatter.format(kpis.possible_duplicate_groups)}</dd>
						<dd class="detail activity-note">Groups with matching customer and order number</dd>
					</div>
					<div>
						<dt>Employees who submitted an order</dt>
						<dd>{countFormatter.format(kpis.submitting_employees_30d)}</dd>
						<dd class="detail activity-note">Last 30 days</dd>
					</div>
				</dl>
				<div class="sources">
					<h3>Email vs. PDF</h3>
					{#if knownSourceOrders > 0}
						<div class="source-track" aria-hidden="true">
							<span style:width={`${kpis.email_orders / knownSourceOrders * 100}%`}></span>
						</div>
						<dl class="source-values">
							<div><dt>Email</dt><dd>{percentFormatter.format(kpis.email_orders / knownSourceOrders)} ({countFormatter.format(kpis.email_orders)})</dd></div>
							<div><dt>PDF</dt><dd>{percentFormatter.format(kpis.pdf_orders / knownSourceOrders)} ({countFormatter.format(kpis.pdf_orders)})</dd></div>
						</dl>
					{:else}
						<p class="detail">No email or PDF sources recorded yet.</p>
					{/if}
					{#if kpis.unknown_source_orders > 0}
						<p class="detail">Unknown source: {countFormatter.format(kpis.unknown_source_orders)}</p>
					{/if}
				</div>
			</section>
		{/if}
	</div>

	<section class="panel orders" aria-labelledby="orders-heading">
		<h2 id="orders-heading">Orders</h2>
		{#if data.orders.length === 0}
			<p class="empty">No orders yet. Submit a document or create a demo order.</p>
		{:else}
			<!-- svelte-ignore a11y_no_noninteractive_tabindex (Keyboard focus enables horizontal table scrolling.) -->
			<div class="table-container" role="region" aria-labelledby="orders-heading" tabindex="0">
				<table aria-labelledby="orders-heading">
					<thead>
						<tr>
							<th scope="col">Order number</th>
							<th scope="col">Customer</th>
							<th scope="col">Status</th>
							<th scope="col">Order date</th>
							<th scope="col">Created at</th>
						</tr>
					</thead>
					<tbody>
						{#each data.orders as order (order.id)}
							<tr>
								<td class="order-number">{order.order_number?.trim() || 'Not provided'}</td>
								<td>{order.customer_name?.trim() || 'Not provided'}</td>
								<td><span class={`status status--${order.status}`}>{statusLabels[order.status]}</span></td>
								<td>
									{#if order.order_date}
										<time datetime={order.order_date}>{order.order_date}</time>
									{:else}
										Not provided
									{/if}
								</td>
								<td>
									<time class="created" datetime={order.created_at}>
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

	<section class="intake" aria-labelledby="submission-heading">
		<h2 id="submission-heading" tabindex="-1">Submit an order</h2>
		{#if intakeFeedback}{@render feedback()}{/if}
		<div class="intake-grid">
			<form
				class="panel ingestion-form"
				method="POST"
				action="?/ingest"
				use:enhance={enhanceIngestion('email')}
				aria-labelledby="email-submission-heading"
				aria-busy={processing === 'email'}
			>
				<h3 id="email-submission-heading">Paste email</h3>
				<label for="source-text">Email text</label>
				<p class="detail" id="source-help">Paste a purchase-order email, up to 20,000 characters.</p>
				<textarea
					class="field-control"
					id="source-text"
					name="source_text"
					bind:value={sourceText}
					rows="5"
					maxlength="20000"
					required
					readonly={processing !== null}
					aria-describedby="source-help"
				></textarea>
				<button class="button" type="submit" disabled={processing !== null}>
					{processing === 'email' ? 'Processing email...' : 'Process order'}
				</button>
			</form>

			<form
				class="panel ingestion-form"
				method="POST"
				enctype="multipart/form-data"
				action="?/ingestPdf"
				use:enhance={enhanceIngestion('pdf')}
				aria-labelledby="pdf-submission-heading"
				aria-busy={processing === 'pdf'}
			>
				<h3 id="pdf-submission-heading">Upload PDF</h3>
				<label for="pdf-file">PDF document</label>
				<p class="detail" id="pdf-help">Text-based PDFs only. Maximum 5 MiB and 10 pages. Scanned PDFs need OCR.</p>
				<input
					class="field-control"
					id="pdf-file"
					type="file"
					name="file"
					accept=".pdf,application/pdf"
					required
					disabled={processing !== null}
					aria-describedby="pdf-help"
				/>
				<button class="button" type="submit" disabled={processing !== null}>
					{processing === 'pdf' ? 'Processing PDF...' : 'Process PDF'}
				</button>
			</form>
		</div>
	</section>
</main>

<style>
	.topbar {
		border-bottom: 1px solid var(--line);
		background: var(--paper);
	}

	.topbar-inner, .workspace {
		width: min(100% - 2 * clamp(1rem, 3.5vw, 3rem), 76rem);
		margin-inline: auto;
	}

	.topbar-inner, .account, .page-heading, .page-actions {
		display: flex;
		align-items: center;
	}

	.topbar-inner { justify-content: space-between; gap: 0.75rem; min-height: 4.25rem; padding-block: 0.625rem; }
	.account { gap: clamp(0.5rem, 2vw, 1rem); min-width: 0; color: var(--muted); font-size: 0.8125rem; }
	.account span { min-width: 0; overflow-wrap: anywhere; }
	.account form, .page-actions form { flex: none; }

	.workspace { display: grid; gap: 1.25rem; padding-block: clamp(1.5rem, 4vw, 3rem); }
	.page-heading { justify-content: space-between; align-items: flex-end; gap: 1rem; padding-bottom: 0.3rem; }
	h1 { font-size: clamp(1.875rem, 4vw, 2.8rem); line-height: 1.08; letter-spacing: -0.06em; }
	h2 { font-size: 1.125rem; letter-spacing: -0.02em; }
	h3 { font-size: 1rem; letter-spacing: -0.015em; }
	.page-actions { flex-wrap: wrap; gap: 0.625rem; }

	.summary, .overview, .intake-grid { display: grid; gap: 0.875rem; }
	.summary { grid-template-columns: repeat(4, minmax(0, 1fr)); }
	.overview.has-metrics { grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr); align-items: stretch; }
	.intake-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }

	.metric, .panel {
		min-width: 0;
		padding: clamp(1rem, 2.2vw, 1.375rem);
		border: 1px solid var(--line);
		border-radius: var(--radius);
		background: var(--paper);
	}

	.metric { display: grid; gap: 0.25rem; align-content: start; }
	.metric h2 { color: var(--muted); font-size: 0.8125rem; font-weight: 650; letter-spacing: 0; }
	.metric-number { color: var(--accent-dark); font-size: clamp(1.625rem, 3vw, 2.275rem); line-height: 1.2; font-weight: 740; font-variant-numeric: tabular-nums; letter-spacing: -0.05em; }
	.review-active { background: var(--warning-pale); border-color: #eddaa9; }
	.review-active .metric-number { color: var(--warning); }
	.detail { font-size: 0.8125rem; color: var(--muted); overflow-wrap: anywhere; }

	.operations dl { margin: 0; font-size: 0.875rem; }
	.operations dl > div { display: grid; grid-template-columns: minmax(0, 1fr) max-content; column-gap: 0.625rem; }
	.operations > dl > div { padding-block: 0.625rem; border-bottom: 1px solid var(--line); }
	.operations dt { font-weight: 550; }
	.operations dd { margin: 0; font-weight: 700; font-variant-numeric: tabular-nums; }
	.operations .activity-note { grid-column: 1 / -1; margin-top: 0.125rem; font-weight: normal; }
	.sources { display: grid; gap: 0.375rem; padding-top: 0.75rem; }
	.source-track { height: 0.375rem; overflow: hidden; border-radius: 0.375rem; background: #d7e5cd; }
	.source-track span { display: block; height: 100%; background: var(--accent); }
	.source-values { display: grid; gap: 0.125rem; }

	.notice {
		padding: 0.75rem 1rem;
		border: 1px solid var(--line);
		border-radius: 0.5rem;
		background: var(--accent-pale);
		color: var(--accent-dark);
		font-size: 0.875rem;
	}

	.notice-intake { margin-bottom: 0.75rem; }
	.notice-review { background: var(--warning-pale); color: var(--warning); }
	.notice-error { background: var(--danger-pale); color: var(--danger); }
	.notice ul { margin-block: 0.25rem 0; padding-inline-start: 1.125rem; }

	.intake > h2 { margin: 0 0 0.75rem; }
	.ingestion-form { display: grid; gap: 0.5rem; justify-items: start; align-content: start; }
	.ingestion-form h3 { margin-bottom: 0.25rem; }
	.ingestion-form label { font-size: 0.875rem; font-weight: 650; }
	.ingestion-form .button { margin-top: 0.25rem; }
	textarea { resize: vertical; }
	input[type='file']::file-selector-button {
		margin-inline-end: 0.625rem;
		padding: 0.35rem 0.55rem;
		border: 0;
		border-radius: 0.375rem;
		background: var(--accent-pale);
		color: var(--accent-dark);
		font: inherit;
		font-size: 0.8125rem;
		font-weight: 650;
		cursor: pointer;
	}

	.orders { padding: 0; overflow: hidden; }
	.orders > h2, .empty { padding: 1rem clamp(1rem, 2.2vw, 1.375rem); }
	.empty { padding-top: 0; color: var(--muted); }
	.table-container { overflow-x: auto; }
	.table-container:focus-visible { outline-offset: -2px; }
	table { width: 100%; min-width: 42rem; border-collapse: collapse; text-align: left; font-size: 0.875rem; }
	th, td { padding: 0.75rem clamp(1rem, 2.2vw, 1.375rem); vertical-align: middle; border-top: 1px solid var(--line); overflow-wrap: anywhere; }
	th { background: #f0f4ef; color: var(--muted); font-size: 0.75rem; font-weight: 650; }
	tbody tr:hover { background: #f7faf6; }
	.order-number { font-weight: 700; }
	time { white-space: nowrap; }
	.created { color: var(--muted); font-size: 0.8125rem; }
	.status { display: inline-block; padding: 0.1875rem 0.5625rem; border-radius: 1rem; background: var(--canvas); color: var(--muted); font-size: 0.75rem; font-weight: 650; white-space: nowrap; }
	.status--completed { background: var(--accent-pale); color: var(--accent-dark); }
	.status--needs_review { background: var(--warning-pale); color: var(--warning); }
	.status--failed { background: var(--danger-pale); color: var(--danger); }

	@media (max-width: 57rem) {
		.overview.has-metrics { grid-template-columns: minmax(0, 1fr); }
	}

	@media (max-width: 43rem) {
		.topbar-inner { align-items: flex-start; }
		.account { flex-wrap: wrap; justify-content: flex-end; }
		.page-heading { align-items: flex-start; flex-direction: column; }
		.summary { grid-template-columns: repeat(2, minmax(0, 1fr)); }
		.intake-grid { grid-template-columns: minmax(0, 1fr); }
		table { table-layout: fixed; }
		th, td { padding-inline: 0.625rem; }
		th:nth-child(1) { width: 6rem; }
		th:nth-child(2) { width: 8rem; }
		th:nth-child(3) { width: 7rem; }
	}
</style>
