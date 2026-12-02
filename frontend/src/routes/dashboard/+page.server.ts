import { fail, redirect } from '@sveltejs/kit';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ locals }) => {
	const { data: { user }, error } = await locals.supabase.auth.getUser();

	if (error || !user) {
		redirect(303, '/login');
	}

	return { email: user.email };
};

export const actions = {
	signout: async ({ locals }) => {
		try {
			const { error } = await locals.supabase.auth.signOut({ scope: 'local' });

			if (error) {
				return fail(500, { message: 'Unable to sign out. Please try again.' });
			}
		} catch {
			return fail(500, { message: 'Unable to sign out. Please try again.' });
		}

		redirect(303, '/login');
	}
} satisfies Actions;
