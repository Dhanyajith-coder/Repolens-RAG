import React from 'react';
import { Handle, NodeProps, Position } from '@xyflow/react';
import {
  AlertTriangle,
  Box,
  FileCode2,
  Folder,
  FolderGit2,
  FunctionSquare,
  GitCommitHorizontal,
  Package,
} from 'lucide-react';
import { ArchNodeCategory, ArchNodeData } from '../../types/repolens';

const CATEGORY_ICON: Record<ArchNodeCategory, React.ComponentType<{ className?: string }>> = {
  root: FolderGit2,
  directory: Folder,
  file: FileCode2,
  class: Box,
  function: FunctionSquare,
  import: GitCommitHorizontal,
  dependency: Package,
};

const CATEGORY_LABEL: Record<ArchNodeCategory, string> = {
  root: 'Repository',
  directory: 'Directory',
  file: 'Source File',
  class: 'Class',
  function: 'Function',
  import: 'Import',
  dependency: 'Dependency',
};

export const ArchitectureNode: React.FC<NodeProps> = ({ data, selected }) => {
  const nodeData = data as ArchNodeData;
  const Icon = CATEGORY_ICON[nodeData.category] || FileCode2;
  const role = nodeData.highlightRole || 'none';
  const isSelected = selected || nodeData.isSelected || role === 'selected';
  const isIssue = nodeData.health === 'issue';
  const isWarning = nodeData.health === 'warning';

  const opacityClass = nodeData.isDimmed ? 'opacity-25' : 'opacity-100';

  return (
    <div
      className={`relative min-w-[210px] max-w-[254px] rounded-xl px-4 py-3.5 bg-white/92 backdrop-blur-xl text-[#0F172A] border transition-all duration-300 shadow-[0_12px_28px_-14px_rgba(15,23,42,0.18)] ${
        isSelected
          ? 'border-[#0B0F17] ring-2 ring-[#0B0F17]/15 shadow-[0_16px_36px_-12px_rgba(15,23,42,0.28)]'
          : isIssue
            ? 'border-red-400 shadow-[0_12px_28px_-12px_rgba(220,38,38,0.2)]'
            : 'border-slate-300/80 hover:border-slate-500'
      } ${opacityClass}`}
    >
      <Handle
        type="target"
        position={Position.Top}
        className={`!w-2.5 !h-2.5 !rounded-full !border-2 !border-white ${
          isIssue
            ? '!bg-red-600'
            : isSelected
              ? '!bg-[#0B0F17]'
              : '!bg-slate-500'
        }`}
      />

      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-[9px] font-mono uppercase tracking-[0.16em] text-[#475569]">
          <Icon
            className={`w-3.5 h-3.5 shrink-0 ${
              isIssue ? 'text-red-600' : isSelected ? 'text-[#2563EB]' : 'text-[#334155]'
            }`}
          />
          <span>{CATEGORY_LABEL[nodeData.category]}</span>
        </div>

        {nodeData.health !== 'healthy' && (
          <span
            className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full border text-[9px] font-mono uppercase tracking-[0.12em] ${
              isIssue
                ? 'border-red-200 bg-red-50 text-red-700'
                : isWarning
                  ? 'border-amber-200 bg-amber-50 text-amber-800'
                  : 'border-slate-200 text-[#475569]'
            }`}
          >
            <AlertTriangle className={`w-2.5 h-2.5 ${isIssue ? 'text-red-600' : 'text-amber-600'}`} />
            <span>{isIssue ? 'Cycle' : 'Coupling'}</span>
          </span>
        )}
      </div>

      <div className="mt-2 font-mono text-xs font-medium truncate text-[#0F172A]">
        {nodeData.label}
      </div>

      <div className="mt-1 flex items-center justify-between gap-2 text-[10px] font-mono text-[#64748B]">
        <span className="truncate">{nodeData.filePath}</span>
        {nodeData.lineRange && <span className="shrink-0">L{nodeData.lineRange}</span>}
      </div>

      {role !== 'none' && role !== 'selected' && (
        <div className="mt-2 pt-2 border-t border-slate-200/80 text-[9px] font-mono uppercase tracking-[0.14em] text-[#2563EB]">
          {role === 'upstream' ? 'Upstream' : 'Downstream'}
        </div>
      )}

      <Handle
        type="source"
        position={Position.Bottom}
        className={`!w-2.5 !h-2.5 !rounded-full !border-2 !border-white ${
          isIssue
            ? '!bg-red-600'
            : isSelected
              ? '!bg-[#0B0F17]'
              : '!bg-slate-500'
        }`}
      />
    </div>
  );
};
