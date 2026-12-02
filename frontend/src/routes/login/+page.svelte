<script lang="ts">
	import type { PageProps } from './$types';

	let { form }: PageProps = $props();
</script>

<svelte:head>
	<title>Sign in | Automated Orders</title>
</svelte:head>

<main>
	<section aria-labelledby="sign-in-heading">
		<h1 id="sign-in-heading">Sign in</h1>
		{#if form?.message}
			<p role="alert">{form.message}</p>
		{/if}
		<form method="POST">
			<div class="field">
				<label for="email">Email</label>
				<input id="email" name="email" type="email" autocomplete="username" required />
			</div>

			<div class="field">
				<label for="password">Password</label>
				<input
					id="password"
					name="password"
					type="password"
					autocomplete="current-password"
					required
				/>
			</div>

			<button type="submit">Sign in</button>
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
		max-width: 26rem;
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

	form,
	.field {
		display: grid;
	}

	form {
		gap: 1.25rem;
	}

	.field {
		gap: 0.5rem;
	}

	label {
		font-weight: 600;
	}

	input,
	button {
		box-sizing: border-box;
		width: 100%;
		min-width: 0;
		min-height: 2.75rem;
		padding: 0.75rem;
		border: 1px solid #6b7280;
		border-radius: 0.375rem;
		font: inherit;
	}

	input {
		background: #fff;
		color: #111827;
	}

	button {
		border-color: #1d4ed8;
		background: #1d4ed8;
		color: #fff;
		font-weight: 600;
		cursor: pointer;
	}

	button:hover {
		background: #1e40af;
	}

	input:focus-visible,
	button:focus-visible {
		outline: 3px solid #1d4ed8;
		outline-offset: 3px;
	}
</style>
