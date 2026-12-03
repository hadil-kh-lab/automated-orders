<div class="brand">
	<span class="mark" aria-hidden="true">
		<span></span><span></span><span></span>
	</span>
	<span>Automated Orders</span>
</div>

<style>
	.brand {
		display: inline-flex;
		align-items: center;
		gap: 0.625rem;
		font-size: 1rem;
		font-weight: 750;
		letter-spacing: -0.02em;
	}

	.mark {
		display: flex;
		flex: none;
		align-items: flex-end;
		justify-content: center;
		gap: 3px;
		width: 2.125rem;
		height: 2.125rem;
		padding: 0.5rem;
		border-radius: 0.5rem;
		background: var(--accent);
	}

	.mark span {
		width: 4px;
		border-radius: 1px;
		background: #d4efce;
	}

	.mark span:nth-child(1) { height: 45%; }
	.mark span:nth-child(2) { height: 70%; }
	.mark span:nth-child(3) { height: 100%; }
</style>
