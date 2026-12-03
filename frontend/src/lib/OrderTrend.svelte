<script lang="ts">
	let { days }: { days: { date: string; count: number }[] } = $props();

	const weekday = new Intl.DateTimeFormat('en-GB', { weekday: 'short', timeZone: 'UTC' });
	const longDate = new Intl.DateTimeFormat('en-GB', {
		weekday: 'long', day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC'
	});
	const countFormatter = new Intl.NumberFormat('en-GB');
	const step = $derived(Math.max(1, Math.ceil(Math.max(0, ...days.map(({ count }) => count)) / 4)));
	const ticks = $derived([4, 3, 2, 1, 0].map((tick) => tick * step));
</script>

<figure aria-labelledby="trend-heading" aria-describedby="trend-period">
	<figcaption>
		<h2 id="trend-heading">Orders over time</h2>
		<p id="trend-period">Last 7 days, Berlin time · based on the orders in this dashboard</p>
	</figcaption>

	<div class="chart" aria-hidden="true">
		<div class="axis">
			{#each ticks as tick (tick)}
				<span>{countFormatter.format(tick)}</span>
			{/each}
		</div>
		<div class="plot">
			{#each days as day, index (day.date)}
				<div class="column" title={longDate.format(new Date(day.date))}>
					<span
						class="bar"
						class:today={index === days.length - 1}
						style:--bar-height={`${day.count / (4 * step) * 100}%`}
					>
						{#if day.count > 0}
							<strong>{countFormatter.format(day.count)}</strong>
						{/if}
					</span>
				</div>
			{/each}
		</div>
		<div class="weekdays">
			{#each days as day, index (day.date)}
				<span class:today-label={index === days.length - 1}>{weekday.format(new Date(day.date))}</span>
			{/each}
		</div>
	</div>

	<table class="visually-hidden">
		<caption>Orders by day for the last seven days</caption>
		<thead><tr><th scope="col">Date</th><th scope="col">Orders</th></tr></thead>
		<tbody>
			{#each days as day (day.date)}
				<tr>
					<th scope="row"><time datetime={day.date}>{longDate.format(new Date(day.date))}</time></th>
					<td>{countFormatter.format(day.count)}</td>
				</tr>
			{/each}
		</tbody>
	</table>
</figure>

<style>
	figure {
		min-width: 0;
		margin: 0;
		padding: clamp(1rem, 3vw, 1.5rem);
		border: 1px solid var(--line);
		border-radius: var(--radius);
		background: var(--paper);
	}

	h2 { font-size: 1.125rem; letter-spacing: -0.02em; }
	figcaption p { margin-top: 0.25rem; color: var(--muted); font-size: 0.8125rem; }

	.chart {
		display: grid;
		grid-template-columns: max-content minmax(0, 1fr);
		grid-template-rows: clamp(9rem, 22vw, 13rem) auto;
		gap: 0.55rem 0.75rem;
		margin-top: 2rem;
		font-variant-numeric: tabular-nums;
	}

	.axis {
		display: flex;
		flex-direction: column;
		justify-content: space-between;
		align-items: end;
		margin-block: -0.55rem;
		color: var(--muted);
		font-size: 0.6875rem;
	}

	.plot, .weekdays {
		display: grid;
		grid-template-columns: repeat(7, minmax(0, 1fr));
		text-align: center;
	}

	.plot {
		background: repeating-linear-gradient(to top, var(--line) 0 1px, transparent 1px 25%);
		border-top: 1px solid var(--line);
	}

	.column {
		display: flex;
		align-items: end;
		justify-content: center;
		min-width: 0;
	}

	.bar {
		position: relative;
		width: min(66%, 2.5rem);
		height: var(--bar-height);
		border-radius: 0.375rem 0.375rem 0 0;
		background: #a7ccb1;
	}

	.bar.today { background: var(--accent); }
	.bar strong {
		position: absolute;
		left: 50%;
		bottom: 100%;
		transform: translateX(-50%);
		margin-bottom: 0.125rem;
		color: var(--ink);
		font-size: 0.6875rem;
		white-space: nowrap;
	}

	.weekdays { grid-column: 2; color: var(--muted); font-size: 0.75rem; }
	.today-label { color: var(--accent-dark); font-weight: 750; }
</style>
