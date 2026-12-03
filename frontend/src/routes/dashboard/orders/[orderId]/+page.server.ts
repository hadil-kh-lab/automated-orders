import { actions as orderActions, loadOrderDetails } from '#lib/server/order-pages.ts';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = loadOrderDetails;

export const actions = {
	signout: orderActions.signout
} satisfies Actions;
