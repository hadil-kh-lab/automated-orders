const berlinDate = new Intl.DateTimeFormat('en-GB', {
	timeZone: 'Europe/Berlin',
	year: 'numeric',
	month: '2-digit',
	day: '2-digit'
});

function calendarDate(date: Date): string {
	const parts = berlinDate.formatToParts(date);
	const year = parts.find((part) => part.type === 'year')?.value;
	const month = parts.find((part) => part.type === 'month')?.value;
	const day = parts.find((part) => part.type === 'day')?.value;
	return `${year}-${month}-${day}`;
}

export function getOrderTrend(orders: { created_at: string }[], now = new Date()) {
	// Use a UTC date as a calendar counter so a Berlin clock change cannot skip a day.
	const date = new Date(`${calendarDate(now)}T00:00:00Z`);
	date.setUTCDate(date.getUTCDate() - 6);
	const dailyCounts = new Map<string, number>();
	for (let day = 0; day < 7; day += 1) {
		dailyCounts.set(date.toISOString().slice(0, 10), 0);
		date.setUTCDate(date.getUTCDate() + 1);
	}

	for (const order of orders) {
		const createdAt = new Date(order.created_at);
		if (createdAt > now) continue;
		const date = calendarDate(createdAt);
		const count = dailyCounts.get(date);
		if (count !== undefined) dailyCounts.set(date, count + 1);
	}

	return Array.from(dailyCounts, ([date, count]) => ({ date, count }));
}
