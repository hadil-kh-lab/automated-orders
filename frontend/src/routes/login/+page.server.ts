import { fail, redirect } from '@sveltejs/kit';
import { isAuthRetryableFetchError } from '@supabase/supabase-js';
import type { Actions } from './$types';

export const actions = {
	default: async ({ request, locals }) => {
		const formData = await request.formData();
		const email = formData.get('email');
		const password = formData.get('password');

		if (
			typeof email !== 'string' ||
			email.trim().length === 0 ||
			typeof password !== 'string' ||
			password.length === 0
		) {
			return fail(400, { success: false, message: 'Enter your email and password.' });
		}

		try {
			const { error } = await locals.supabase.auth.signInWithPassword({
				email: email.trim(),
				password
			});

			if (error) {
				console.error('Supabase sign-in error', {
					code: error.code,
					status: error.status
				});

				if (isAuthRetryableFetchError(error) || error.status === 0 || (error.status ?? 0) >= 500) {
					return fail(503, {
						success: false,
						message: 'Sign-in is temporarily unavailable. Please try again later.'
					});
				}

				return fail(400, {
					success: false,
					message: 'Unable to sign in. Check your email and password.'
				});
			}
		} catch {
			return fail(503, {
				success: false,
				message: 'Sign-in is temporarily unavailable. Please try again later.'
			});
		}

		redirect(303, '/dashboard');
	}
} satisfies Actions;
