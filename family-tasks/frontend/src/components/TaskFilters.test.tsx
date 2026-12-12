import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import '../lib/i18n';
import { TaskFilters } from './TaskFilters';
describe('TaskFilters', () => {
  it('selects a due-date filter', () => {
    const onChange = vi.fn();
    render(<TaskFilters due="any" onChange={onChange} />);
    fireEvent.click(screen.getByRole('button', { name: 'Overdue' }));
    expect(onChange).toHaveBeenCalledWith('overdue');
  });
});
