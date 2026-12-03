<script lang="ts">
	import { enhance, type SubmitFunction } from '$app/forms';
	import { goto } from '$app/navigation';
	import { navigating } from '$app/state';
	import { untrack } from 'svelte';
	import { rangeError, type DashboardPeriod } from '#lib/dashboard-period.ts';
	import WorkspaceHeader from '#lib/WorkspaceHeader.svelte';
	import OrderTrend from '#lib/OrderTrend.svelte';
	import type { PageProps } from './$types';

	let { data, form }: PageProps = $props();
	let selectedPeriod = $state<DashboardPeriod>(untrack(() => data.period.period));
	let rangeStart = $state(untrack(() => data.period.start));
	let rangeEnd = $state(untrack(() => data.period.end));
	let periodError = $state('');
	const periods: { value: DashboardPeriod; label: string }[] = [
		{ value: '7d', label: '7 days' }, { value: '30d', label: '30 days' },
		{ value: '1y', label: '1 year' }, { value: 'custom', label: 'Custom range' }
	];
	$effect(() => {
		selectedPeriod = data.period.period;
		rangeStart = data.period.start;
		rangeEnd = data.period.end;
	});
	async function changePeriod(period: DashboardPeriod) {
		periodError = period === 'custom' ? rangeError(rangeStart, rangeEnd, data.period.today) : '';
		if (periodError) return;
		const query = new URLSearchParams({ period });
		if (period === 'custom') {
			query.set('start', rangeStart);
			query.set('end', rangeEnd);
		}
		try {
			await goto(`/dashboard?${query}`, { reset: false });
		} catch {
			periodError = 'Unable to update the dashboard. Please try again.';
		}
	}
	let processing = $state(false);
	let submissionError = $state('');
	let demoDialog: HTMLDialogElement;
	let demoOrderNumber = $state('');
	let demoOrderDate = $state('');
	let demoCustomer = $state('Demo Office Supplies');
	let demoAddress = $state('10 Example Street, 10115 Berlin');
	let demoItems = $state([
		{ id: 0, product_code: 'DEMO-KB-01', description: 'Demo keyboard', quantity: 2, unit: 'pieces' }
	]);
	let nextItemId = 1;

	function openDemo() {
		demoOrderNumber = `DEMO-${crypto.randomUUID().replaceAll('-', '').slice(0, 12).toUpperCase()}`;
		demoOrderDate = new Intl.DateTimeFormat('en-CA', {
			timeZone: 'Europe/Berlin', year: 'numeric', month: '2-digit', day: '2-digit'
		}).format(new Date());
		demoCustomer = 'Demo Office Supplies';
		demoAddress = '10 Example Street, 10115 Berlin';
		demoItems = [{ id: nextItemId++, product_code: 'DEMO-KB-01', description: 'Demo keyboard', quantity: 2, unit: 'pieces' }];
		submissionError = '';
		form = null;
		demoDialog.showModal();
	}

	const enhanceDemo: SubmitFunction = ({ cancel }) => {
		if (processing) { cancel(); return; }
		processing = true;
		submissionError = '';
		form = null;
		return async ({ result, update }) => {
			const succeeded = result.type === 'success' && result.data?.success === true;
			try {
				if (result.type === 'error') {
					submissionError = 'Unable to create the demo order. Please try again.';
					return;
				}
				if (succeeded) demoDialog.close();
				await update({ reset: false });
			} catch {
				submissionError = succeeded
					? 'Demo order saved, but the dashboard could not refresh. Reload the page.'
					: 'Unable to create the demo order. Please try again.';
			} finally {
				processing = false;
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
	<title>Admin Dashboard | Automated Orders</title>
</svelte:head>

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
		</div>
	{:else if form?.message || submissionError}
		<p class="notice notice-error" role="alert">{submissionError || form?.message}</p>
	{/if}
{/snippet}

<WorkspaceHeader email={data.email} dashboard />

<main class="workspace" aria-labelledby="dashboard-heading">
	<div class="page-heading">
		<div class="heading-with-demo">
			<h1 id="dashboard-heading">Admin Dashboard</h1>
			<button class="button button--quiet" type="button" onclick={openDemo} disabled={processing}>
				Create demo order
			</button>
		</div>
		<div class="period-toolbar" aria-busy={!!navigating.to}>
			<div class="period-buttons" role="group" aria-label="Dashboard period">
				{#each periods as period (period.value)}
					<button type="button" class:active={selectedPeriod === period.value}
						aria-pressed={selectedPeriod === period.value} disabled={!!navigating.to}
						onclick={() => {
							selectedPeriod = period.value;
							periodError = '';
							if (period.value !== 'custom') void changePeriod(period.value);
						}}>{period.label}</button>
				{/each}
			</div>
			<p class="period-caption" role="status">{navigating.to ? 'Updating dashboard…' : `${data.period.label} · Berlin time`}</p>
		</div>
	</div>
	{#if selectedPeriod === 'custom'}
		<form class="custom-range" onsubmit={(event) => { event.preventDefault(); void changePeriod('custom'); }}>
			<label>From<input class="field-control" type="date" bind:value={rangeStart} max={rangeEnd || data.period.today} required /></label>
			<label>To<input class="field-control" type="date" bind:value={rangeEnd} min={rangeStart} max={data.period.today} required /></label>
			<button class="button" type="submit" disabled={!!navigating.to}>Apply range</button>
		</form>
	{/if}
	{#if periodError}<p class="notice notice-error" role="alert">{periodError}</p>{/if}

	<p class="visually-hidden" role="status">
		{#if processing}Creating demo order...
		{/if}
	</p>

	{@render feedback()}

	{#if data.kpis}
		{@const kpis = data.kpis}
		<section class="summary" aria-label="Order metrics">
			<article class="metric">
				<h2>Orders submitted</h2>
				<p class="metric-number">{countFormatter.format(kpis.total_orders)}</p>
				<p class="detail">Selected period</p>
			</article>
			<article class="metric">
				<h2>Completed orders</h2>
				<p class="metric-number">{countFormatter.format(kpis.completed_orders)}</p>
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
					<p class="detail">No extraction attempts in this period.</p>
				{/if}
			</article>
		</section>
	{:else}
		<p class="notice" role="status">Order metrics are temporarily unavailable.</p>
	{/if}

	<div class="overview">
		{#if data.orderTrend}
			<OrderTrend days={data.orderTrend} period={data.period.label} />
		{:else}
			<p class="notice" role="status">Order trend is temporarily unavailable.</p>
		{/if}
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
						<dd>{countFormatter.format(kpis.submitting_employees)}</dd>
						<dd class="detail activity-note">Selected period</dd>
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
						<p class="detail">No email or PDF orders in this period.</p>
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
			<p class="empty">No orders yet. Submit an email or PDF on the main page, or create a demo order.</p>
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
								<td class="order-number">
									<a class="order-link" href={`/dashboard/orders/${order.id}`} aria-label={`View order ${order.order_number?.trim() || order.id}`}>
										{order.order_number?.trim() || 'No order number'}
									</a>
								</td>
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

</main>

<dialog
	bind:this={demoDialog}
	class="demo-dialog"
	aria-labelledby="demo-heading"
	aria-describedby="demo-help"
	oncancel={(event) => { if (processing) event.preventDefault(); }}
>
	<form method="POST" action="?/createDemo" use:enhance={enhanceDemo} aria-busy={processing}>
		<div class="demo-heading">
			<h2 id="demo-heading">Try a demo order</h2>
			<button class="button button--quiet" type="button" aria-label="Close demo order" onclick={() => demoDialog.close()} disabled={processing}>✕</button>
		</div>
		<p class="detail" id="demo-help">This example shows the details saved in an order. Change any field or add items, then save it to see it in your dashboard.</p>
		{#if submissionError || (form && !('success' in form) && form.message)}
			<p class="notice notice-error" role="alert">{submissionError || form?.message}</p>
		{/if}
		<fieldset disabled={processing} class="demo-fields">
			<legend class="visually-hidden">Demo order details</legend>
			<div class="demo-grid">
				<label>Order number<input class="field-control" name="order_number" bind:value={demoOrderNumber} maxlength="500" required /></label>
				<label>Order date<input class="field-control" type="date" name="order_date" bind:value={demoOrderDate} required /></label>
			</div>
			<label>Customer name<input class="field-control" name="customer_name" bind:value={demoCustomer} maxlength="500" required /></label>
			<label>Customer address<textarea class="field-control" name="customer_address" bind:value={demoAddress} rows="2" maxlength="2000" required></textarea></label>
			<div class="demo-heading">
				<h3>Order items</h3>
				<span class="detail">{demoItems.length} / 50 items</span>
			</div>
			{#each demoItems as item, index (item.id)}
				<fieldset class="demo-item">
					<legend>Item {index + 1}</legend>
					<div class="demo-grid">
						<label>Product code<input class="field-control" name="product_code" bind:value={item.product_code} maxlength="500" required /></label>
						<label>Description<input class="field-control" name="description" bind:value={item.description} maxlength="500" required /></label>
						<label>Quantity<input class="field-control" type="number" name="quantity" bind:value={item.quantity} min="0" step="any" oninput={(event) => event.currentTarget.setCustomValidity(Number(event.currentTarget.value) > 0 ? '' : 'Enter a quantity greater than zero.')} required /></label>
						<label>Unit<input class="field-control" name="unit" bind:value={item.unit} maxlength="500" required /></label>
					</div>
					{#if demoItems.length > 1}
						<button class="remove-item" type="button" aria-label={`Remove item ${index + 1}`} onclick={() => { demoItems = demoItems.filter((entry) => entry.id !== item.id); }}>Remove item</button>
					{/if}
				</fieldset>
			{/each}
			<button class="button button--quiet add-item" type="button" disabled={demoItems.length >= 50} onclick={() => { demoItems = [...demoItems, { id: nextItemId++, product_code: '', description: '', quantity: 1, unit: 'pieces' }]; }}>Add item</button>
		</fieldset>
		<p class="detail">Saving creates a completed demo order using the details above.</p>
		<div class="demo-actions">
			<button class="button button--quiet" type="button" onclick={() => demoDialog.close()} disabled={processing}>Cancel</button>
			<button class="button" type="submit" disabled={processing}>{processing ? 'Saving demo order...' : 'Save demo order'}</button>
		</div>
	</form>
</dialog>

<style>
	.demo-dialog { width: min(42rem, calc(100% - 2rem)); max-height: calc(100dvh - 2rem); margin: auto; padding: clamp(1rem, 3vw, 1.75rem); border: 1px solid var(--line); border-radius: var(--radius); background: var(--paper); color: var(--ink); box-shadow: 0 1.5rem 5rem #17262033; }
	.demo-dialog::backdrop { background: #17262099; }
	.demo-dialog form, .demo-fields { display: grid; gap: 1rem; }
	.demo-heading { display: flex; align-items: center; justify-content: space-between; gap: 1rem; }
	.demo-heading h2 { font-size: 1.375rem; }
	.demo-heading h3 { font-size: 1rem; }
	.demo-fields { min-width: 0; margin: 0; padding: 0; border: 0; }
	.demo-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.875rem; }
	.demo-dialog label { display: grid; gap: 0.375rem; min-width: 0; font-size: 0.875rem; font-weight: 600; }
	.demo-dialog textarea { resize: vertical; }
	.demo-item { min-width: 0; margin: 0; padding: 0.875rem; border: 1px solid var(--line); border-radius: 0.5rem; }
	.demo-item legend { padding-inline: 0.25rem; font-size: 0.8125rem; color: var(--muted); }
	.remove-item { margin-top: 0.75rem; padding: 0.25rem 0; border: 0; background: transparent; color: var(--danger); text-decoration: underline; cursor: pointer; font-size: 0.8125rem; }
	.add-item { justify-self: start; }
	.demo-actions { display: flex; justify-content: flex-end; flex-wrap: wrap; gap: 0.625rem; padding-top: 0.75rem; border-top: 1px solid var(--line); }
	.workspace { width: min(100% - 2 * clamp(1rem, 3.5vw, 3rem), 76rem); margin-inline: auto; }
	.page-heading, .heading-with-demo { display: flex; align-items: center; }

	.workspace { display: grid; gap: 1.25rem; padding-block: clamp(1.5rem, 4vw, 3rem); }
	.page-heading { justify-content: space-between; flex-wrap: wrap; gap: 1rem; padding-bottom: 0.3rem; }
	h1 { font-size: clamp(1.875rem, 4vw, 2.8rem); line-height: 1.08; letter-spacing: -0.06em; }
	h2 { font-size: 1.125rem; letter-spacing: -0.02em; }
	.heading-with-demo { flex-wrap: wrap; gap: 0.875rem; }
	.heading-with-demo > button { flex-shrink: 0; }
	.period-toolbar { display: grid; justify-items: end; gap: 0.375rem; margin-left: auto; }
	.period-buttons { display: inline-flex; padding: 0.25rem; border: 1px solid var(--line); border-radius: 0.625rem; background: var(--paper); }
	.period-buttons button { min-height: 2.25rem; padding: 0.375rem 0.75rem; border: 0; border-radius: 0.375rem; background: transparent; color: var(--muted); font: inherit; font-size: 0.8125rem; font-weight: 650; white-space: nowrap; cursor: pointer; }
	.period-buttons button:hover { background: var(--accent-pale); color: var(--accent-dark); }
	.period-buttons button.active { background: var(--accent); color: white; }
	.period-buttons button:disabled { opacity: 0.65; cursor: wait; }
	.custom-range { display: flex; justify-content: flex-end; align-items: flex-end; flex-wrap: wrap; gap: 0.625rem; }
	.custom-range label { font-size: 0.8125rem; font-weight: 650; color: var(--muted); }
	.custom-range label { display: grid; gap: 0.375rem; }
	.custom-range input { font-size: 0.875rem; }
	.period-caption { color: var(--muted); font-size: 0.75rem; }

	.summary, .overview { display: grid; gap: 0.875rem; }
	.summary { grid-template-columns: repeat(4, minmax(0, 1fr)); }
	.overview { grid-template-columns: minmax(0, 1fr); }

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

	.operations dl { margin: 0; font-size: 1rem; }
	.operations dl > div { display: grid; grid-template-columns: minmax(0, 1fr) max-content; column-gap: 0.625rem; }
	.operations > dl > div { padding-block: 0.875rem; border-bottom: 1px solid var(--line); }
	.operations dt { font-weight: 550; }
	.operations dd { margin: 0; font-weight: 700; font-variant-numeric: tabular-nums; }
	.operations .detail { font-size: 0.875rem; }
	.operations .activity-note { grid-column: 1 / -1; margin-top: 0.25rem; font-weight: normal; }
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

	.notice-review { background: var(--warning-pale); color: var(--warning); }
	.notice-error { background: var(--danger-pale); color: var(--danger); }
	.notice ul { margin-block: 0.25rem 0; padding-inline-start: 1.125rem; }

	.orders { padding: 0; overflow: hidden; }
	.orders > h2, .empty { padding: 1rem clamp(1rem, 2.2vw, 1.375rem); }
	.empty { padding-top: 0; color: var(--muted); }
	.table-container { overflow-x: auto; }
	.table-container:focus-visible { outline-offset: -2px; }
	table { width: 100%; min-width: 42rem; border-collapse: collapse; text-align: left; font-size: 0.875rem; }
	th, td { padding: 0.75rem clamp(1rem, 2.2vw, 1.375rem); vertical-align: middle; border-top: 1px solid var(--line); overflow-wrap: anywhere; }
	th { background: #f0f4ef; color: var(--muted); font-size: 0.75rem; font-weight: 650; }
	tbody tr { position: relative; }
	tbody tr:hover, tbody tr:focus-within { background: #f7faf6; }
	.order-link { color: var(--accent-dark); text-decoration: underline; text-underline-offset: 0.2em; }
	.order-link::after { content: ''; position: absolute; inset: 0; }
	.order-link:focus-visible { outline: none; }
	.order-link:focus-visible::after { outline: 2px solid var(--accent); outline-offset: -2px; }
	.order-number { font-weight: 700; }
	time { white-space: nowrap; }
	.created { color: var(--muted); font-size: 0.8125rem; }
	.status { display: inline-block; padding: 0.1875rem 0.5625rem; border-radius: 1rem; background: var(--canvas); color: var(--muted); font-size: 0.75rem; font-weight: 650; white-space: nowrap; }
	.status--completed { background: var(--accent-pale); color: var(--accent-dark); }
	.status--needs_review { background: var(--warning-pale); color: var(--warning); }
	.status--failed { background: var(--danger-pale); color: var(--danger); }

	@media (max-width: 43rem) {
		.demo-grid { grid-template-columns: minmax(0, 1fr); }
		.page-heading { align-items: center; flex-wrap: wrap; }
		.summary { grid-template-columns: repeat(2, minmax(0, 1fr)); }
		table { table-layout: fixed; }
		th, td { padding-inline: 0.625rem; }
		th:nth-child(1) { width: 6rem; }
		th:nth-child(2) { width: 8rem; }
		th:nth-child(3) { width: 7rem; }
	}
</style>
