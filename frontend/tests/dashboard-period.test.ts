import assert from 'node:assert/strict';
import { test } from 'node:test';
import { getDashboardPeriod, rangeError } from '../src/lib/dashboard-period.ts';
import { getTrendBuckets } from '../src/lib/order-trend.ts';

test('presets include today and use Berlin dates across midnight and daylight saving', () => {
	const now = new Date('2026-03-29T22:30:00Z'); // Already 30 March in Berlin.
	const period = (value: string) => getDashboardPeriod(new URLSearchParams({ period: value }), now);
	assert.equal(period('7d').start, '2026-03-24');
	assert.equal(period('7d').end, '2026-03-30');
	assert.equal(period('30d').start, '2026-03-01');
	assert.equal(period('1y').start, '2025-03-31');
});

test('one year handles leap days', () => {
	const leap = getDashboardPeriod(new URLSearchParams({ period: '1y' }), new Date('2024-02-29T12:00:00Z'));
	assert.equal(leap.start, '2023-03-01');
	assert.equal(leap.end, '2024-02-29');
});

test('custom ranges preserve both inclusive dates and reject invalid ranges', () => {
	const params = new URLSearchParams({ period: 'custom', start: '2026-02-01', end: '2026-02-01' });
	const selected = getDashboardPeriod(params, new Date('2026-03-01T12:00:00Z'));
	assert.equal(selected.start, selected.end);
	assert.ok(rangeError('2026-02-30', '2026-03-01', '2026-03-01'));
	assert.ok(rangeError('2026-03-02', '2026-03-01', '2026-03-01'));
	assert.ok(rangeError('2026-03-01', '2026-03-02', '2026-03-01'));
	assert.ok(rangeError('2000-01-01', '2026-03-01', '2026-03-01'));
});

test('long charts group counts by month without losing orders at partial month boundaries', () => {
	const start = new Date('2025-12-04T00:00:00Z');
	const days = Array.from({ length: 365 }, (_, index) => ({
		date: new Date(start.getTime() + index * 86_400_000).toISOString().slice(0, 10), count: 1
	}));
	const trend = getTrendBuckets(days);
	assert.equal(trend.unit, 'month');
	assert.equal(trend.buckets.length, 13);
	assert.equal(trend.buckets[0].count, 28);
	assert.equal(trend.buckets.at(-1)?.count, 3);
	assert.equal(trend.buckets.reduce((sum, bucket) => sum + bucket.count, 0), 365);
	assert.equal(getTrendBuckets(days.slice(0, 30)).buckets.length, 30);
	assert.equal(getTrendBuckets(days.slice(0, 1)).buckets.length, 1);
});
