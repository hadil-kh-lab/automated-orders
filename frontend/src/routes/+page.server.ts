import { actions as orderActions, loadWorkspace } from '#lib/server/order-pages.ts';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
	const { email } = await loadWorkspace(event);
	return { email };
};

export const actions = {
	ingest: orderActions.ingest,
	ingestPdf: orderActions.ingestPdf,
	signout: orderActions.signout
} satisfies Actions;
