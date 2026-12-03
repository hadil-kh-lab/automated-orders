<script lang="ts">
	import WorkspaceHeader from '#lib/WorkspaceHeader.svelte';
	import type { PageProps } from './$types';

	let { data, form }: PageProps = $props();
	const statusLabels = {
		pending: 'Pending', processing: 'Processing', needs_review: 'Needs review',
		completed: 'Completed', failed: 'Failed'
	};
	const sourceLabels = { email: 'Email', pdf: 'PDF', demo: 'Demo' };
	const quantityFormatter = new Intl.NumberFormat('en-GB', { maximumSignificantDigits: 15 });
	const dateTimeFormatter = new Intl.DateTimeFormat('en-GB', {
		dateStyle: 'medium', timeStyle: 'short', timeZone: 'UTC'
	});
</script>

<svelte:head>
	<title>Order {data.order.order_number?.trim() || 'details'} | Automated Orders</title>
</svelte:head>

<WorkspaceHeader email={data.email} dashboard />

<main class="workspace" aria-labelledby="order-heading">
	<a class="back-link" href="/dashboard">← Back to orders</a>
	<div class="page-heading">
		<div>
			<p class="eyebrow">Order details</p>
			<h1 id="order-heading">{data.order.order_number?.trim() || 'No order number'}</h1>
		</div>
		<span class={`status status--${data.order.status}`}>{statusLabels[data.order.status]}</span>
	</div>

	{#if form?.message}<p class="notice" role="alert">{form.message}</p>{/if}

	<section class="panel" aria-labelledby="information-heading">
		<h2 id="information-heading">Order information</h2>
		<dl class="information">
			<div><dt>Customer</dt><dd>{data.order.customer_name?.trim() || 'Not provided'}</dd></div>
			<div><dt>Customer address</dt><dd class="address">{data.order.customer_address?.trim() || 'Not provided'}</dd></div>
			<div>
				<dt>Order date</dt>
				<dd>{#if data.order.order_date}<time datetime={data.order.order_date}>{data.order.order_date}</time>{:else}Not provided{/if}</dd>
			</div>
			<div><dt>Source</dt><dd>{data.order.source_type ? sourceLabels[data.order.source_type] : 'Unknown'}</dd></div>
			<div>
				<dt>Created at</dt>
				<dd><time datetime={data.order.created_at}>{dateTimeFormatter.format(new Date(data.order.created_at))} UTC</time></dd>
			</div>
			<div><dt>Order ID</dt><dd class="identifier">{data.order.id}</dd></div>
		</dl>
	</section>

	<section class="panel items" aria-labelledby="items-heading">
		<div class="section-heading">
			<h2 id="items-heading">Order items</h2>
			<p>{data.order.items.length} {data.order.items.length === 1 ? 'item' : 'items'}</p>
		</div>
		{#if data.order.items.length === 0}
			<p class="empty">No items were extracted for this order.</p>
		{:else}
			<!-- svelte-ignore a11y_no_noninteractive_tabindex (Keyboard focus enables horizontal table scrolling.) -->
			<div class="table-container" role="region" aria-labelledby="items-heading" tabindex="0">
				<table aria-labelledby="items-heading">
					<thead><tr>
						<th scope="col">Line</th><th scope="col">Product code</th>
						<th scope="col">Description</th><th scope="col" class="quantity">Quantity</th><th scope="col">Unit</th>
					</tr></thead>
					<tbody>
						{#each data.order.items as item (item.id)}
							<tr>
								<td>{item.line_number}</td>
								<th scope="row">{item.product_code?.trim() || 'Not provided'}</th>
								<td>{item.description?.trim() || 'Not provided'}</td>
								<td class="quantity">{item.quantity === null ? 'Not provided' : quantityFormatter.format(item.quantity)}</td>
								<td>{item.unit?.trim() || 'Not provided'}</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		{/if}
	</section>

	<details class="panel source">
		<summary>Original source text</summary>
		{#if data.order.source_text?.trim()}
			<pre>{data.order.source_text}</pre>
		{:else}
			<p>No source text is available for this order.</p>
		{/if}
	</details>
</main>

<style>
	.workspace { width: min(100% - 2 * clamp(1rem, 3.5vw, 3rem), 76rem); margin-inline: auto; display: grid; gap: 1.25rem; padding-block: clamp(1.5rem, 4vw, 3rem); }
	.back-link { justify-self: start; color: var(--accent-dark); font-size: 0.875rem; text-underline-offset: 0.2em; }
	.page-heading { display: flex; justify-content: space-between; align-items: center; gap: 1rem; }
	.eyebrow { color: var(--muted); font-size: 0.875rem; margin-bottom: 0.375rem; }
	h1 { font-size: clamp(1.875rem, 4vw, 2.8rem); line-height: 1.08; letter-spacing: -0.06em; overflow-wrap: anywhere; }
	h2 { font-size: 1.125rem; letter-spacing: -0.02em; }
	.panel { min-width: 0; padding: clamp(1rem, 2.2vw, 1.375rem); border: 1px solid var(--line); border-radius: var(--radius); background: var(--paper); }
	.information { margin: 1rem 0 0; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 1.25rem; }
	dt { color: var(--muted); font-size: 0.8125rem; margin-bottom: 0.25rem; }
	dd { margin: 0; font-size: 0.9375rem; overflow-wrap: anywhere; }
	.address { white-space: pre-line; }
	.identifier { font-size: 0.8125rem; }
	.status { flex-shrink: 0; padding: 0.25rem 0.75rem; border-radius: 1rem; background: var(--canvas); color: var(--muted); font-size: 0.8125rem; font-weight: 650; }
	.status--completed { background: var(--accent-pale); color: var(--accent-dark); }
	.status--needs_review { background: var(--warning-pale); color: var(--warning); }
	.status--failed { background: var(--danger-pale); color: var(--danger); }
	.items { padding: 0; overflow: hidden; }
	.section-heading { display: flex; justify-content: space-between; gap: 1rem; padding: 1rem clamp(1rem, 2.2vw, 1.375rem); }
	.section-heading p, .empty, .source p { color: var(--muted); font-size: 0.875rem; }
	.empty { padding: 0 clamp(1rem, 2.2vw, 1.375rem) 1rem; }
	.table-container { overflow-x: auto; }
	.table-container:focus-visible { outline-offset: -2px; }
	table { width: 100%; min-width: 40rem; border-collapse: collapse; text-align: left; font-size: 0.875rem; }
	th, td { padding: 0.875rem clamp(1rem, 2.2vw, 1.375rem); border-top: 1px solid var(--line); overflow-wrap: anywhere; }
	thead th { background: #f0f4ef; color: var(--muted); font-size: 0.75rem; font-weight: 650; }
	tbody th { font-weight: 650; }
	.quantity { text-align: right; font-variant-numeric: tabular-nums; }
	summary { cursor: pointer; color: var(--accent-dark); font-weight: 650; }
	.source pre { white-space: pre-wrap; overflow-wrap: anywhere; font: inherit; font-size: 0.875rem; margin: 1rem 0 0; }
	.source p { margin-top: 1rem; }
	.notice { padding: 0.75rem 1rem; border-radius: 0.5rem; background: var(--danger-pale); color: var(--danger); }
	@media (max-width: 50rem) { .information { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
	@media (max-width: 30rem) { .information { grid-template-columns: minmax(0, 1fr); } .page-heading { align-items: flex-start; flex-direction: column; } }
</style>
