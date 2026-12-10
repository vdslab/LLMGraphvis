import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import ToolCall from '../components/chat/ToolCall';
import { getToolDescriptions } from '../services/api';
import { resetToolDescriptionsForTest } from '../hooks/useToolDescriptions';

vi.mock('../services/api', () => ({ getToolDescriptions: vi.fn() }));

const execution = { tool_name: 'analysis_detect_communities', status: 'completed' };

describe('ToolCall summary tooltip', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetToolDescriptionsForTest();
  });

  it('shows the tool summary on hover and focus', async () => {
    getToolDescriptions.mockResolvedValue({
      data: [{ name: 'analysis_detect_communities', summary: 'Detect communities.' }],
    });
    render(<ToolCall execution={execution} />);

    const name = await screen.findByText(/analysis_/, { selector: '.toolcall__name--described' });
    expect(screen.queryByRole('tooltip')).toBeNull();

    fireEvent.mouseEnter(name);
    expect(screen.getByRole('tooltip')).toHaveTextContent('Detect communities.');
    expect(name).toHaveAttribute('aria-describedby', screen.getByRole('tooltip').id);

    fireEvent.mouseLeave(name);
    expect(screen.queryByRole('tooltip')).toBeNull();

    fireEvent.focus(name);
    expect(screen.getByRole('tooltip')).toBeInTheDocument();
  });

  it('shares one request across tool calls', async () => {
    getToolDescriptions.mockResolvedValue({ data: [] });
    render(<><ToolCall execution={execution} /><ToolCall execution={execution} /></>);
    await vi.waitFor(() => expect(getToolDescriptions).toHaveBeenCalledTimes(1));
  });

  it('falls back to the bare name when summaries cannot be loaded', async () => {
    getToolDescriptions.mockRejectedValue(new Error('down'));
    render(<ToolCall execution={execution} />);
    await vi.waitFor(() => expect(getToolDescriptions).toHaveBeenCalled());

    const name = screen.getByText(/analysis_/);
    expect(name).toHaveAttribute('title', 'analysis_detect_communities');
    fireEvent.mouseEnter(name);
    expect(screen.queryByRole('tooltip')).toBeNull();
  });
});
