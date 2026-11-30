import { describe, it, expect } from 'vitest';
import {
  timeAgo,
  formatDate,
  isEscalated,
  CATEGORIES,
  LOCATIONS,
  URGENCIES,
  STATUSES,
  DEPARTMENTS,
} from '../utils/helpers';

describe('Helper Utility Tests', () => {
  it('exports standardized campus taxonomy lists', () => {
    expect(CATEGORIES).toContain('Electrical');
    expect(CATEGORIES).toContain('Plumbing');
    expect(LOCATIONS).toContain('Library');
    expect(STATUSES).toContain('Submitted');
    expect(STATUSES).toContain('Resolved');
    expect(DEPARTMENTS).toContain('Electrician');
    expect(URGENCIES.map((u) => u.level)).toContain('Critical');
  });

  it('formats time ago correctly for recent dates', () => {
    const now = new Date();
    expect(timeAgo(now.toISOString())).toBe('Just now');

    const tenMinsAgo = new Date(Date.now() - 10 * 60 * 1000).toISOString();
    expect(timeAgo(tenMinsAgo)).toBe('10m ago');

    const twoHoursAgo = new Date(Date.now() - 2 * 3600 * 1000).toISOString();
    expect(timeAgo(twoHoursAgo)).toBe('2h ago');

    const threeDaysAgo = new Date(Date.now() - 3 * 86400 * 1000).toISOString();
    expect(timeAgo(threeDaysAgo)).toBe('3d ago');
  });

  it('calculates 48-hour SLA escalation accurately', () => {
    const freshTicket = {
      createdAt: new Date().toISOString(),
      status: 'In Progress',
    };
    expect(isEscalated(freshTicket)).toBe(false);

    const oldTicket = {
      createdAt: new Date(Date.now() - 50 * 3600 * 1000).toISOString(),
      status: 'Submitted',
    };
    expect(isEscalated(oldTicket)).toBe(true);

    const resolvedOldTicket = {
      createdAt: new Date(Date.now() - 100 * 3600 * 1000).toISOString(),
      status: 'Resolved',
    };
    expect(isEscalated(resolvedOldTicket)).toBe(false);
  });
});
