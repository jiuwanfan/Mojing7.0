import { Terminal } from 'lucide-react';
import { useWorkflowStore } from '../store/workflowStore';

export function ConsolePanel() {
  const logs = useWorkflowStore((state) => state.logs);

  return (
    <section className="col-start-2 border-t border-line bg-[#0f1318]">
      <div className="flex h-9 items-center gap-2 border-b border-line px-3 text-xs font-semibold text-slate-300">
        <Terminal className="h-4 w-4 text-mint" />
        Console / Queue
      </div>
      <div className="h-[calc(100%-36px)] overflow-auto p-3 font-mono text-[11px] text-slate-400">
        {logs.map((line, index) => (
          <div key={`${line}-${index}`}>{line}</div>
        ))}
      </div>
    </section>
  );
}
