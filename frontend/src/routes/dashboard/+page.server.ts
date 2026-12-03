import { actions as orderActions, loadDashboard } from '#lib/server/order-pages.ts';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = loadDashboard;

export const actions = {
	createDemo: orderActions.createDemo,
	signout: orderActions.signout
} satisfies Actions;
