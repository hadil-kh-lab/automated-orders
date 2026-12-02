<script lang="ts">
	import type { PageProps } from './$types';

	let { data, form }: PageProps = $props();
</script>

<svelte:head>
	<title>Dashboard | Automated Orders</title>
</svelte:head>

<main>
	<section aria-labelledby="dashboard-heading">
		<h1 id="dashboard-heading">Dashboard</h1>
		<p>Signed in as {data.email}</p>
		{#if form?.message}
			<p role="alert">{form.message}</p>
		{/if}
		<form method="POST" action="?/signout">
			<button type="submit">Sign out</button>
		</form>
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
		max-width: 36rem;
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

	p[role='alert'],
	form {
		margin-top: 1.25rem;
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

	button:hover {
		background: #1e40af;
	}

	button:focus-visible {
		outline: 3px solid #1d4ed8;
		outline-offset: 3px;
	}
</style>
