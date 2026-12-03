<script lang="ts">
	import Brand from '#lib/Brand.svelte';

	let { email, dashboard = false }: { email: string | null; dashboard?: boolean } = $props();
</script>

<header class="topbar">
	<div class="topbar-inner">
		<a class="brand-link" href="/" aria-label="Automated Orders home"><Brand /></a>
		<div class="account">
			{#if email}<span>{email}</span>{/if}
			<form method="POST" action="?/signout">
				<button class="button button--quiet" type="submit">Sign out</button>
			</form>
			<a class="button" href={dashboard ? '/' : '/dashboard'}>{dashboard ? 'Back to main page' : 'Admin Dashboard'}</a>
		</div>
	</div>
</header>


<style>
	.topbar {
		border-bottom: 1px solid var(--line);
		background: var(--paper);
	}

	.topbar-inner {
		width: min(100% - 2 * clamp(1rem, 3.5vw, 3rem), 76rem);
		margin-inline: auto;
	}

	.topbar-inner, .account {
		display: flex;
		align-items: center;
	}

	.topbar-inner { justify-content: space-between; gap: 0.75rem; min-height: 4.25rem; padding-block: 0.625rem; }
	.account { gap: clamp(0.5rem, 2vw, 1rem); min-width: 0; color: var(--muted); font-size: 0.8125rem; }
	.account span { min-width: 0; overflow-wrap: anywhere; }
	.account form { flex: none; }

	.brand-link { color: inherit; text-decoration: none; }
	@media (max-width: 43rem) {
		.topbar-inner { align-items: flex-start; }
		.account { flex-wrap: wrap; justify-content: flex-end; }
	}
</style>
