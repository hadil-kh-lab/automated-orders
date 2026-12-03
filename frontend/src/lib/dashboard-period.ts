export type DashboardPeriod = '7d' | '30d' | '1y' | 'custom';

export function berlinCalendarDate(now = new Date()): string {
	const parts = new Intl.DateTimeFormat('en-GB', {
		timeZone: 'Europe/Berlin', year: 'numeric', month: '2-digit', day: '2-digit'
	}).formatToParts(now);
	return ['year', 'month', 'day'].map((type) => parts.find((part) => part.type === type)?.value).join('-');
}

export function isCalendarDate(value: string): boolean {
	return /^\d{4}-\d{2}-\d{2}$/.test(value) && !Number.isNaN(Date.parse(value)) &&
		new Date(value).toISOString().slice(0, 10) === value;
}

export function rangeError(start: string, end: string, today: string): string {
	if (!isCalendarDate(start) || !isCalendarDate(end)) return 'Choose a start and end date.';
	if (start > end) return 'The start date must be on or before the end date.';
	if (end > today) return 'The end date must be on or before today.';
	if ((Date.parse(end) - Date.parse(start)) / 86_400_000 >= 3660) return 'Choose a range of up to 10 years.';
	return '';
}

export function getDashboardPeriod(params: URLSearchParams, now = new Date()) {
	const today = berlinCalendarDate(now);
	const requested = params.get('period');
	const period: DashboardPeriod = requested === '30d' || requested === '1y' || requested === 'custom'
		? requested : '7d';
	let start = params.get('start') ?? '';
	let end = params.get('end') ?? '';
	if (period === 'custom') {
		const message = rangeError(start, end, today);
		if (message) throw new Error(message);
	} else {
		end = today;
		const date = new Date(`${today}T00:00:00Z`);
		if (period === '1y') {
			const year = date.getUTCFullYear() - 1;
			const month = date.getUTCMonth();
			const day = Math.min(date.getUTCDate(), new Date(Date.UTC(year, month + 1, 0)).getUTCDate());
			date.setUTCFullYear(year, month, day);
			date.setUTCDate(date.getUTCDate() + 1);
		} else {
			date.setUTCDate(date.getUTCDate() - (period === '30d' ? 29 : 6));
		}
		start = date.toISOString().slice(0, 10);
	}
	const formatter = new Intl.DateTimeFormat('en-GB', {
		day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC'
	});
	return {
		period, start, end, today,
		label: `${formatter.format(new Date(start))} – ${formatter.format(new Date(end))}`
	};
}
