import { BACKEND_API_URL } from '$app/env/private';
import { getDashboardPeriod, isCalendarDate } from '#lib/dashboard-period.ts';
import type { TrendDay } from '#lib/order-trend.ts';
import { error as pageError, fail, redirect } from '@sveltejs/kit';
import type { Actions, RequestEvent } from '@sveltejs/kit';

type OrderSummary = {
	id: string;
	created_by: string;
	order_number: string | null;
	customer_name: string | null;
	order_date: string | null;
	status: 'pending' | 'processing' | 'needs_review' | 'completed' | 'failed';
	created_at: string;
};

type OrderItem = {
	id: string;
	line_number: number;
	product_code: string | null;
	description: string | null;
	quantity: number | null;
	unit: string | null;
};

type OrderDetails = OrderSummary & {
	customer_address: string | null;
	source_type: 'email' | 'pdf' | 'demo' | null;
	source_text: string | null;
	items: OrderItem[];
};

type IngestionResult = {
	id: string;
	status: 'completed' | 'needs_review';
	review_reasons: string[];
};

const kpiCountFields = [
	'total_orders', 'completed_orders', 'needs_review', 'awaiting_review_over_24_hours',
	'submitting_employees', 'email_orders', 'pdf_orders', 'unknown_source_orders',
	'possible_duplicate_groups', 'extraction_attempts', 'successful_extractions'
] as const;

type DashboardKpis = Record<(typeof kpiCountFields)[number], number> & {
	oldest_awaiting_review: { order_number: string | null; wait_seconds: number } | null;
};

function isCount(value: unknown): value is number {
	return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0;
}

function isDashboardKpis(value: unknown): value is DashboardKpis {
	if (!value || typeof value !== 'object' || Array.isArray(value)) return false;
	const kpis = value as Record<string, unknown>;
	if (!kpiCountFields.every((field) => isCount(kpis[field]))) return false;

	const oldest = kpis.oldest_awaiting_review;
	return oldest === null || (
		!!oldest && typeof oldest === 'object' &&
		'order_number' in oldest && (oldest.order_number === null || typeof oldest.order_number === 'string') &&
		'wait_seconds' in oldest && isCount(oldest.wait_seconds)
	);
}

const unavailableMessage = 'Orders are temporarily unavailable. Please try again later.';
const uuidPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function isIngestionResult(value: unknown): value is IngestionResult {
	if (!value || typeof value !== 'object' || Array.isArray(value)) return false;
	const result = value as Record<string, unknown>;
	return (
		typeof result.id === 'string' && uuidPattern.test(result.id) &&
		(result.status === 'completed' || result.status === 'needs_review') &&
		Array.isArray(result.review_reasons) &&
		result.review_reasons.every((reason: unknown) => typeof reason === 'string' && reason.trim().length > 0)
	);
}

function isOrderSummary(value: unknown): value is OrderSummary {
	if (!value || typeof value !== 'object' || Array.isArray(value)) return false;
	const order = value as Record<string, unknown>;

	return (
		typeof order.id === 'string' &&
		uuidPattern.test(order.id) &&
		typeof order.created_by === 'string' &&
		uuidPattern.test(order.created_by) &&
		(order.order_number === null || typeof order.order_number === 'string') &&
		(order.customer_name === null || typeof order.customer_name === 'string') &&
		(order.order_date === null ||
			(typeof order.order_date === 'string' &&
				/^\d{4}-\d{2}-\d{2}$/.test(order.order_date) &&
				!Number.isNaN(Date.parse(order.order_date)) &&
				new Date(order.order_date).toISOString().slice(0, 10) === order.order_date)) &&
		(order.status === 'pending' ||
			order.status === 'processing' ||
			order.status === 'needs_review' ||
			order.status === 'completed' ||
			order.status === 'failed') &&
		typeof order.created_at === 'string' &&
		/^\d{4}-\d{2}-\d{2}T/.test(order.created_at) &&
		!Number.isNaN(Date.parse(order.created_at))
	);
}

async function fetchBackend(
	fetch: typeof globalThis.fetch,
	path: '/me' | '/orders' | '/orders/kpis' | `/orders/${string}`,
	accessToken: string
): Promise<unknown> {
	let response: Response | undefined;

	try {
		response = await fetch(`${BACKEND_API_URL}${path}`, {
			headers: { Authorization: `Bearer ${accessToken}` },
			signal: AbortSignal.timeout(10_000),
			cache: 'no-store'
		});
	} catch {
		response = undefined;
	}

	if (response?.status === 401) {
		redirect(303, '/login');
	}

	if (response?.status === 404 && path.startsWith('/orders/') && !path.startsWith('/orders/dashboard?')) {
		pageError(404, 'Order not found. It may no longer be available.');
	}

	if (!response?.ok) {
		if (path.startsWith('/orders/dashboard?')) return null;
		pageError(503, unavailableMessage);
	}

	let payload: unknown;

	try {
		payload = await response.json();
	} catch {
		if (path.startsWith('/orders/dashboard?')) return null;
		pageError(503, unavailableMessage);
	}

	return payload;
}

type LoadEvent = Pick<RequestEvent, 'locals' | 'fetch'>;

export const loadWorkspace = async ({ locals, fetch }: LoadEvent) => {
	const { data: { user }, error } = await locals.supabase.auth.getUser();

	if (error || !user) {
		redirect(303, '/login');
	}

	const { data: { session } } = await locals.supabase.auth.getSession();
	const accessToken = session?.access_token;

	if (!accessToken) {
		redirect(303, '/login');
	}

	const profile = await fetchBackend(fetch, '/me', accessToken);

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

	return { email: profile.email, accessToken };
};

export const loadDashboard = async (event: LoadEvent & Pick<RequestEvent, 'url'>) => {
	const { email, accessToken } = await loadWorkspace(event);
	const { fetch } = event;
	let period;
	try {
		period = getDashboardPeriod(event.url.searchParams);
	} catch (error) {
		pageError(400, error instanceof Error ? error.message : 'Choose a valid date range.');
	}
	const query = new URLSearchParams({ start_date: period.start, end_date: period.end });

	const [orderList, metrics] = await Promise.all([
		fetchBackend(fetch, '/orders', accessToken),
		fetchBackend(fetch, `/orders/dashboard?${query}`, accessToken)
	]);

	if (!Array.isArray(orderList) || !orderList.every(isOrderSummary)) {
		pageError(503, unavailableMessage);
	}

	const orders: OrderSummary[] = orderList.map((order) => ({
		id: order.id,
		created_by: order.created_by,
		order_number: order.order_number,
		customer_name: order.customer_name,
		order_date: order.order_date,
		status: order.status,
		created_at: order.created_at
	}));

	const report = metrics as { kpis?: unknown; order_trend?: unknown } | null;
	const validReport = report && isDashboardKpis(report.kpis) && Array.isArray(report.order_trend) &&
		report.order_trend.every((day: unknown) => !!day && typeof day === 'object' &&
			'date' in day && typeof day.date === 'string' && isCalendarDate(day.date) &&
			'count' in day && isCount(day.count));

	return {
		email,
		orders,
		period,
		orderTrend: validReport ? report.order_trend as TrendDay[] : null,
		kpis: validReport ? report.kpis as DashboardKpis : null
	};
};

function isOrderDetails(value: unknown): value is OrderDetails {
	if (!isOrderSummary(value)) return false;
	const order = value as OrderSummary & Record<string, unknown>;
	const isNullableText = (field: unknown) => field === null || typeof field === 'string';
	return (
		isNullableText(order.customer_address) &&
		isNullableText(order.source_text) &&
		(order.source_type === null || order.source_type === 'email' ||
			order.source_type === 'pdf' || order.source_type === 'demo') &&
		Array.isArray(order.items) && order.items.every((item: unknown) => {
			if (!item || typeof item !== 'object') return false;
			const line = item as Record<string, unknown>;
			return typeof line.id === 'string' && uuidPattern.test(line.id) &&
				typeof line.line_number === 'number' && Number.isSafeInteger(line.line_number) && line.line_number > 0 &&
				isNullableText(line.product_code) && isNullableText(line.description) &&
				isNullableText(line.unit) &&
				(line.quantity === null || (typeof line.quantity === 'number' && Number.isFinite(line.quantity)));
		})
	);
}

export const loadOrderDetails = async (event: LoadEvent & { params: { orderId?: string } }) => {
	const { email, accessToken } = await loadWorkspace(event);
	const orderId = event.params.orderId;
	if (!orderId || !uuidPattern.test(orderId)) pageError(404, 'Order not found.');
	const order = await fetchBackend(event.fetch, `/orders/${orderId}`, accessToken);
	if (!isOrderDetails(order) || order.id.toLowerCase() !== orderId.toLowerCase()) {
		pageError(503, 'Order details are temporarily unavailable. Please try again later.');
	}
	return { email, order };
};

async function getSubmissionAccessToken(locals: App.Locals): Promise<string | undefined> {
	const { data: { user }, error } = await locals.supabase.auth.getUser();
	if (error || !user) return undefined;

	const { data: { session }, error: sessionError } = await locals.supabase.auth.getSession();
	return sessionError ? undefined : session?.access_token;
}

export const actions = {
	ingest: async ({ request, locals, fetch }) => {
		let sourceText = '';
		const reject = (status: number, message: string) => fail(status, {
			action: 'ingest' as const,
			success: false as const,
			message,
			source_text: sourceText
		});

		try {
			const value = (await request.formData()).get('source_text');
			if (typeof value === 'string') sourceText = value;
		} catch {
			return reject(422, 'Enter the email text and try again.');
		}

		let accessToken: string | undefined;
		try {
			accessToken = await getSubmissionAccessToken(locals);
		} catch {
			return reject(503, 'Sign-in verification is temporarily unavailable. Please try again.');
		}

		if (!accessToken) {
			redirect(303, '/login');
		}

		if (!sourceText.trim() || sourceText.length > 20_000) {
			return reject(422, 'Enter non-blank email text of at most 20,000 characters.');
		}

		const message = 'Order processing is temporarily unavailable. Please try again later.';
		let response: Response | undefined;
		try {
			response = await fetch(`${BACKEND_API_URL}/orders`, {
				method: 'POST',
				headers: {
					Authorization: `Bearer ${accessToken}`,
					'Content-Type': 'application/json'
				},
				body: JSON.stringify({ source_text: sourceText }),
				cache: 'no-store',
				signal: AbortSignal.timeout(60_000)
			});
		} catch {
			response = undefined;
		}

		if (!response) return reject(503, message);
		if (response.status === 401) redirect(303, '/login');
		if (response.status === 400 || response.status === 422) {
			return reject(422, 'Unable to process this text as an order. Check the purchase-order details and try again.');
		}
		if (response.status !== 201) return reject(503, message);

		let result: unknown;
		try {
			result = await response.json();
		} catch {
			result = undefined;
		}

		if (!isIngestionResult(result)) {
			return reject(503, message);
		}

		return {
			action: 'ingest' as const,
			success: true as const,
			message: result.status === 'completed' ? 'Order processed and saved.' : 'Order saved and needs review.',
			review_reasons: result.review_reasons
		};
	},
	ingestPdf: async ({ request, locals, fetch }) => {
		const reject = (status: number, message: string) => fail(status, {
			action: 'ingestPdf' as const,
			success: false as const,
			message
		});

		let accessToken: string | undefined;
		try {
			accessToken = await getSubmissionAccessToken(locals);
		} catch {
			return reject(503, 'Sign-in verification is temporarily unavailable. Please try again.');
		}

		if (!accessToken) redirect(303, '/login');

		let file: FormDataEntryValue | null;
		try {
			file = (await request.formData()).get('file');
		} catch {
			return reject(422, 'Choose a PDF file and try again.');
		}

		if (!(file instanceof File) || file.size === 0) {
			return reject(422, 'Choose a non-empty PDF file.');
		}
		if (file.size > 5 * 1024 * 1024) {
			return reject(413, 'The PDF file must not exceed 5 MiB.');
		}

		const body = new FormData();
		body.set('file', file, file.name);
		const message = 'PDF processing is temporarily unavailable. Please try again later.';
		let response: Response | undefined;
		try {
			response = await fetch(`${BACKEND_API_URL}/orders/pdf`, {
				method: 'POST',
				headers: { Authorization: `Bearer ${accessToken}` },
				body,
				cache: 'no-store',
				signal: AbortSignal.timeout(60_000)
			});
		} catch {
			response = undefined;
		}

		if (!response) return reject(503, message);
		if (response.status === 401) redirect(303, '/login');
		if (response.status === 413) return reject(413, 'The PDF file must not exceed 5 MiB.');
		if (response.status === 422) {
			return reject(422, 'Unable to process this PDF as an order. Use an unencrypted, text-based PDF with at most 10 readable pages and 20,000 text characters. Scanned pages need OCR.');
		}
		if (response.status !== 201) return reject(503, message);

		let result: unknown;
		try {
			result = await response.json();
		} catch {
			result = undefined;
		}

		if (!isIngestionResult(result)) return reject(503, message);

		return {
			action: 'ingestPdf' as const,
			success: true as const,
			message: result.status === 'completed' ? 'Order processed and saved from PDF.' : 'Order saved from PDF and needs review.',
			review_reasons: result.review_reasons
		};
	},
	createDemo: async ({ request, locals, fetch }) => {
		const reject = (message: string, status = 503) => fail(status, { message });
		const unavailable = 'Unable to create the demo order. Please try again later.';
		let demo;
		try {
			const fields = await request.formData();
			const codes = fields.getAll('product_code');
			const descriptions = fields.getAll('description');
			const quantities = fields.getAll('quantity');
			const units = fields.getAll('unit');
			if (codes.length < 1 || codes.length > 50 ||
				[descriptions, quantities, units].some((values) => values.length !== codes.length)) {
				return reject('Include between 1 and 50 complete items.', 422);
			}
			demo = {
				order_number: fields.get('order_number'),
				customer_name: fields.get('customer_name'),
				customer_address: fields.get('customer_address'),
				order_date: fields.get('order_date'),
				items: codes.map((code, index) => ({
					product_code: code,
					description: descriptions[index],
					quantity: typeof quantities[index] === 'string' ? Number(quantities[index]) : null,
					unit: units[index]
				}))
			};
		} catch {
			return reject('Check the demo order details and try again.', 422);
		}
		let accessToken: string | undefined;
		try {
			accessToken = await getSubmissionAccessToken(locals);
		} catch {
			return reject('Sign-in verification is temporarily unavailable. Please try again.');
		}
		if (!accessToken) redirect(303, '/login');

		const response = await fetch(`${BACKEND_API_URL}/orders/demo`, {
			method: 'POST',
			headers: { Authorization: `Bearer ${accessToken}`, 'Content-Type': 'application/json' },
			body: JSON.stringify(demo),
			cache: 'no-store',
			signal: AbortSignal.timeout(25_000)
		}).catch(() => undefined);

		if (response?.status === 401) redirect(303, '/login');
		if (response?.status === 422) {
			return reject('Complete all fields, use a valid date, and enter a quantity greater than zero for each item.', 422);
		}
		if (response?.status !== 201) return reject(unavailable);

		const result: unknown = await response.json().catch(() => undefined);
		if (!isIngestionResult(result)) return reject(unavailable);

		return {
			success: true as const,
			message: 'Demo order saved.',
			review_reasons: result.review_reasons
		};
	},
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
