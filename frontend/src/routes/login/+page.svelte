<script lang="ts">
	import Brand from '#lib/Brand.svelte';
	import type { PageProps } from './$types';

	let { form }: PageProps = $props();
</script>

<svelte:head>
	<title>Sign in | Automated Orders</title>
</svelte:head>

<main>
	<div class="sign-in">
		<div class="brand-panel">
			<Brand />
			<p>Submit purchase orders and track their status in one place.</p>
		</div>

		<section aria-labelledby="sign-in-heading">
			<h1 id="sign-in-heading">Sign in</h1>
			<p class="intro">Use your employee email and password.</p>
			{#if form?.message}
				<p class="alert" role="alert">{form.message}</p>
			{/if}
			<form method="POST">
				<div class="field">
					<label for="email">Email</label>
					<input class="field-control" id="email" name="email" type="email" autocomplete="username" required />
				</div>

				<div class="field">
					<label for="password">Password</label>
					<input
						class="field-control"
						id="password"
						name="password"
						type="password"
						autocomplete="current-password"
						required
					/>
				</div>

				<button class="button" type="submit">Sign in</button>
			</form>
		</section>
	</div>
</main>

<style>
	main {
		display: grid;
		min-height: 100svh;
		place-items: center;
		padding: clamp(1rem, 4vw, 3rem);
	}

	.sign-in {
		display: grid;
		grid-template-columns: 0.95fr 1.05fr;
		width: min(100%, 56rem);
		border: 1px solid var(--line);
		border-radius: 1.125rem;
		background: var(--paper);
		overflow: hidden;
		box-shadow: 0 15px 48px #173a2414;
	}

	.brand-panel {
		display: flex;
		flex-direction: column;
		justify-content: space-between;
		gap: 3rem;
		padding: clamp(1.5rem, 4vw, 3rem);
		background: var(--accent-dark);
		background-image: radial-gradient(ellipse at 100% 100%, #2c6949, transparent 65%);
		color: #f4fbf0;
	}

	.brand-panel p {
		max-width: 16ch;
		font-size: clamp(1.375rem, 3.2vw, 2.25rem);
		line-height: 1.2;
		font-weight: 650;
		letter-spacing: -0.035em;
	}

	section { padding: clamp(1.5rem, 5vw, 3.25rem); }
	h1 { font-size: clamp(1.75rem, 4vw, 2.25rem); line-height: 1.2; letter-spacing: -0.055em; }
	.intro { margin-top: 0.5rem; color: var(--muted); font-size: 0.9375rem; }
	form, .field { display: grid; }
	form { gap: 1rem; margin-top: 1.75rem; }
	.field { gap: 0.375rem; }
	label { font-size: 0.875rem; font-weight: 650; }
	button { margin-top: 0.25rem; }
	.alert { margin-top: 1rem; padding: 0.75rem; border-radius: 0.5rem; color: var(--danger); background: var(--danger-pale); }

	@media (max-width: 40rem) {
		.sign-in { grid-template-columns: minmax(0, 1fr); max-width: 27rem; }
		.brand-panel { gap: 1.25rem; }
		.brand-panel p { max-width: 26ch; }
	}
</style>
