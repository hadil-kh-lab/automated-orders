<script lang="ts">
	import { enhance, type SubmitFunction } from '$app/forms';
	import Brand from '#lib/Brand.svelte';
	import type { PageProps } from './$types';

	let { form }: PageProps = $props();
	let showPassword = $state(false);
	let submitting = $state(false);
	let submissionError = $state('');

	const signIn: SubmitFunction = ({ cancel }) => {
		if (submitting) {
			cancel();
			return;
		}
		submitting = true;
		submissionError = '';
		form = null;

		return async ({ result, update }) => {
			try {
				if (result.type === 'error') {
					submissionError = 'Unable to sign in. Please try again.';
					return;
				}
				await update({ reset: false });
			} catch {
				submissionError = 'Unable to complete sign-in. Please try again.';
			} finally {
				submitting = false;
			}
		};
	};
</script>

<svelte:head>
	<title>Sign in | Automated Orders</title>
	<meta name="description" content="Turn purchase-order emails and PDFs into organized orders. Sign in to your Automated Orders workspace." />
</svelte:head>

{#snippet icon(name: string)}
	<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
		{#if name === 'lock'}
			<rect x="5" y="10" width="14" height="11" rx="2" /><path d="M8 10V7a4 4 0 0 1 8 0v3M12 14v3" />
		{:else if name === 'eye'}
			<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z" /><circle cx="12" cy="12" r="3" />
			{#if showPassword}<path d="m3 3 18 18" />{/if}
		{/if}
	</svg>
{/snippet}

<div class="login-page">
	<a class="skip-link" href="#sign-in">Skip to sign in</a>
	<header class="site-header">
		<div class="header-inner">
			<a class="brand-link" href="/" aria-label="Automated Orders home"><Brand /></a>
			<nav aria-label="Main navigation">
				<a class="header-sign-in" href="#sign-in">Sign in</a>
			</nav>
		</div>
	</header>

	<main>
		<div class="hero">
			<section class="product-intro" aria-labelledby="product-heading">
				<h1 id="product-heading">Your orders.<br /><span>All in one place.</span></h1>
				<p class="hero-description">Submit purchase orders and track their progress in one shared workspace.</p>
			</section>

			<section class="sign-in-panel" id="sign-in" aria-labelledby="sign-in-heading">
				<div class="sign-in-inner">
					<h2 id="sign-in-heading">Welcome back.</h2>
					<p class="form-intro">Sign in to manage your orders.</p>
					{#if form?.message || submissionError}
						<p class="alert" id="sign-in-error" role="alert">{submissionError || form?.message}</p>
					{/if}
					<form method="POST" use:enhance={signIn} aria-busy={submitting} aria-describedby={form?.message || submissionError ? 'sign-in-error' : undefined}>
						<div class="field">
							<label for="email">Work email</label>
							<input class="field-control" id="email" name="email" type="email" placeholder="you@company.com" autocomplete="username" required />
						</div>
						<div class="field">
							<label for="password">Password</label>
							<div class="password-field">
								<input class="field-control" id="password" name="password" type={showPassword ? 'text' : 'password'} placeholder="Enter your password" autocomplete="current-password" required />
								<button class="password-toggle" type="button" onclick={() => showPassword = !showPassword} aria-label={showPassword ? 'Hide password' : 'Show password'} aria-pressed={showPassword} aria-controls="password">{@render icon('eye')}</button>
							</div>
						</div>
						<button class="button submit-button" type="submit" disabled={submitting}>{submitting ? 'Signing in…' : 'Sign in'}</button>
						<span class="visually-hidden" role="status">{submitting ? 'Signing in. Please wait.' : ''}</span>
					</form>
					<p class="access-note">Need help? Contact your workspace administrator.</p>
					<div class="employee-note">{@render icon('lock')} For authorized employees only</div>
				</div>
			</section>
		</div>

	</main>

	<footer><span>Automated Orders</span><span>Employee workspace</span></footer>
</div>

<style>
	.login-page { display: flex; flex-direction: column; min-height: 100svh; background: #f6f8f5; }
	.skip-link { position: absolute; top: -5rem; left: 1rem; z-index: 2; padding: 0.75rem 1rem; background: white; color: var(--accent-dark); }
	.skip-link:focus { top: 1rem; }
	.site-header { border-bottom: 1px solid var(--line); background: #fff; }
	.header-inner { max-width: 80rem; margin: 0 auto; padding: 1.25rem 3rem; display: flex; justify-content: space-between; align-items: center; gap: 1.5rem; }
	a { color: inherit; text-decoration: none; }
	.brand-link { display: inline-flex; }
	nav { font-size: 0.875rem; font-weight: 600; }
	.header-sign-in { display: inline-flex; align-items: center; min-height: 2.75rem; padding: 0.5rem 1.125rem; border: 1px solid var(--line); border-radius: 0.5rem; }
	.header-sign-in:hover { background: var(--accent-pale); }
	main { display: flex; flex: 1; }
	.hero { display: grid; grid-template-columns: 1.15fr 1fr; width: 100%; max-width: 80rem; margin: 0 auto; }
	.product-intro { display: flex; flex-direction: column; justify-content: center; padding: 5rem 3rem; }
	h1 { font-size: clamp(2.5rem, 4.2vw, 3.75rem); font-weight: 600; letter-spacing: -0.055em; line-height: 1.15; }
	h1 span { color: var(--accent); }
	.hero-description { max-width: 25rem; margin-top: 1.5rem; color: var(--muted); font-size: 1.0625rem; line-height: 1.75; }
	.sign-in-panel { display: grid; align-items: center; padding: 4.5rem 3rem; background: #fff; border-left: 1px solid var(--line); scroll-margin-top: 1.5rem; }
	.sign-in-inner { width: 100%; max-width: 23rem; margin: auto; }
	.sign-in-panel h2 { font-size: 2rem; letter-spacing: -0.045em; line-height: 1.2; font-weight: 600; }
	.form-intro { margin-top: 0.625rem; color: var(--muted); font-size: 1rem; }
	form, .field { display: grid; }
	form { gap: 1.25rem; margin-top: 2rem; }
	.field { gap: 0.5rem; }
	label { font-size: 0.875rem; font-weight: 650; }
	.field-control { min-height: 3.125rem; border-color: #c9d4c7; padding: 0.75rem 0.875rem; }
	.field-control::placeholder { color: #73806f; opacity: 1; }
	.password-field { position: relative; }
	.password-field input { padding-right: 3.25rem; }
	.password-toggle { position: absolute; top: 3px; right: 3px; display: grid; place-items: center; width: 2.75rem; height: calc(100% - 6px); padding: 0; border: 0; border-radius: 0.375rem; color: var(--muted); background: transparent; cursor: pointer; }
	.password-toggle:hover { color: var(--accent); background: var(--accent-pale); }
	:global(.login-page svg) { width: 1.25rem; height: 1.25rem; flex: none; }
	.submit-button { min-height: 3.125rem; margin-top: 0.25rem; font-size: 0.9375rem; }
	.access-note { margin-top: 1.5rem; color: var(--muted); font-size: 0.875rem; line-height: 1.75; }
	.employee-note { display: flex; align-items: center; gap: 0.5rem; margin-top: 2rem; padding-top: 1.25rem; border-top: 1px solid var(--line); color: var(--muted); font-size: 0.8125rem; }
	:global(.employee-note svg) { width: 1rem; height: 1rem; }
	.alert { margin-top: 1.25rem; padding: 0.875rem; border: 1px solid #eacac3; border-radius: 0.5rem; color: var(--danger); background: var(--danger-pale); font-size: 0.875rem; }
	footer { display: flex; justify-content: space-between; gap: 1rem; width: 100%; max-width: 80rem; margin: 0 auto; padding: 1.5rem 3rem; font-size: 0.8125rem; color: var(--muted); }
	@media (max-width: 64rem) {
		.header-inner, footer { padding-inline: 1.75rem; }
		.hero { grid-template-columns: 1fr 1fr; }
		.product-intro { padding: 4rem 1.75rem; }
		.sign-in-panel { padding: 4rem 2rem; }
	}
	@media (max-width: 47rem) {
		.header-inner { padding: 1rem 1.25rem; }
		.hero { grid-template-columns: minmax(0, 1fr); }
		.product-intro { padding: 2.5rem 1.5rem; }
		h1 { font-size: clamp(2rem, 7.5vw, 3rem); }
		.hero-description { max-width: 28rem; margin-top: 1rem; font-size: 1rem; }
		.sign-in-panel { padding: 2.5rem 1.5rem; border-left: 0; border-top: 1px solid var(--line); }
		.sign-in-inner { max-width: 28rem; }
		footer { padding: 1.5rem; }
	}
	@media (prefers-reduced-motion: no-preference) {
		:global(html:has(.login-page)) { scroll-behavior: smooth; }
	}
</style>
