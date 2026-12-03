export type TrendDay = { date: string; count: number };

export function getTrendBuckets(days: TrendDay[]) {
	const monthly = days.length > 62;
	const yearly = days.length > 730;
	const buckets = new Map<string, { date: string; end: string; count: number }>();
	for (const day of days) {
		const key = day.date.slice(0, yearly ? 4 : monthly ? 7 : 10);
		const bucket = buckets.get(key);
		if (bucket) {
			bucket.end = day.date;
			bucket.count += day.count;
		} else {
			buckets.set(key, { date: day.date, end: day.date, count: day.count });
		}
	}
	const formatter = new Intl.DateTimeFormat('en-GB', {
		timeZone: 'UTC',
		...(yearly ? { year: 'numeric' as const } : monthly ? { month: 'short' as const, year: '2-digit' as const }
			: days.length <= 7 ? { weekday: 'short' as const } : { day: 'numeric' as const, month: 'short' as const })
	});
	return {
		unit: yearly ? 'year' : monthly ? 'month' : 'day',
		buckets: [...buckets.values()].map((bucket) => ({
			...bucket, label: formatter.format(new Date(bucket.date))
		}))
	};
}
