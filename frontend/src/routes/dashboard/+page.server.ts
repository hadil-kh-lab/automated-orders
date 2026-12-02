import { BACKEND_API_URL } from '$app/env/private';
import { error as pageError, fail, redirect } from '@sveltejs/kit';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ locals, fetch }) => {
	const { data: { user }, error } = await locals.supabase.auth.getUser();

	if (error || !user) {
		redirect(303, '/login');
	}

	const { data: { session } } = await locals.supabase.auth.getSession();
	const accessToken = session?.access_token;

	if (!accessToken) {
		redirect(303, '/login');
	}

	const unavailableMessage = 'Dashboard is temporarily unavailable. Please try again later.';
	let response: Response | undefined;

	try {
		response = await fetch(`${BACKEND_API_URL}/me`, {
			headers: { Authorization: `Bearer ${accessToken}` },
			signal: AbortSignal.timeout(10_000),
			cache: 'no-store'
		});
	} catch {
		response = undefined;
	}

	if (!response) {
		pageError(503, unavailableMessage);
	}

	if (response.status === 401) {
		redirect(303, '/login');
	}

	if (!response.ok) {
		pageError(503, unavailableMessage);
	}

	let profile: unknown;

	try {
		profile = await response.json();
	} catch {
		profile = null;
	}

	if (
		!profile ||
		typeof profile !== 'object' ||
		!('id' in profile) ||
		typeof profile.id !== 'string' ||
		profile.id !== user.id ||
		!('email' in profile) ||
		(typeof profile.email !== 'string' && profile.email !== null)
	) {
		pageError(503, unavailableMessage);
	}

	return { email: profile.email };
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
