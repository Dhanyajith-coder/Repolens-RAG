import React from 'react';
import { BaseEdge, EdgeProps, getSmoothStepPath } from '@xyflow/react';
import { ArchEdgeMeta } from '../../types/repolens';

function buildCorridorPath(
  sourceX: number,
  sourceY: number,
  targetX: number,
  targetY: number
): string {
  const dropY = sourceY + 32;
  const riseY = targetY - 40;
  const dx = targetX - sourceX;
  const gapX =
    Math.abs(dx) > 420
      ? sourceX + (dx > 0 ? 165 : -165)
      : (sourceX + targetX) / 2;

  return [
    `M ${sourceX} ${sourceY}`,
    `L ${sourceX} ${dropY}`,
    `L ${gapX} ${dropY}`,
    `L ${gapX} ${riseY}`,
    `L ${targetX} ${riseY}`,
    `L ${targetX} ${targetY}`,
  ].join(' ');
}

export const ArchitectureEdge: React.FC<EdgeProps> = ({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  data,
  animated,
  style,
}) => {
  const edgeMeta = (data || {}) as Partial<ArchEdgeMeta> & {
    isDimmed?: boolean;
    isHighlighted?: boolean;
  };

  const [smoothStepPath] = getSmoothStepPath({
    sourceX,
    sourceY,
    sourcePosition,
    targetX,
    targetY,
    targetPosition,
    borderRadius: 10,
    offset: 36,
  });

  const edgePath =
    targetY > sourceY + 40
      ? smoothStepPath
      : buildCorridorPath(sourceX, sourceY, targetX, targetY);

  const isIssue = edgeMeta.health === 'issue';
  const isHighlighted = Boolean(edgeMeta.isHighlighted);
  const baseStroke = isIssue
    ? '#DC2626'
    : isHighlighted
      ? '#2563EB'
      : 'rgba(51, 65, 85, 0.36)';
  const opacity = edgeMeta.isDimmed ? 0.16 : isIssue || isHighlighted ? 0.96 : 0.78;
  const strokeWidth = isIssue || isHighlighted ? 1.85 : 1.2;
  const isActivePath = !edgeMeta.isDimmed;

  return (
    <>
      <BaseEdge
        id={id}
        path={edgePath}
        className={isIssue && isActivePath ? 'bio-edge-pulse' : undefined}
        style={{
          ...style,
          stroke: baseStroke,
          strokeWidth,
          opacity,
          strokeDasharray: isIssue ? '5 4' : undefined,
          transition: 'opacity 280ms ease, stroke 280ms ease',
        }}
      />
      {isActivePath && (animated || isHighlighted || isIssue) && (
        <path
          d={edgePath}
          fill="none"
          stroke={isIssue ? '#DC2626' : isHighlighted ? '#2563EB' : 'rgba(51, 65, 85, 0.4)'}
          strokeWidth={isIssue || isHighlighted ? 1.6 : 1.1}
          strokeDasharray="6 10"
          className="pointer-events-none"
        />
      )}
      {isActivePath && (isIssue || isHighlighted) && (
        <circle r={3} fill={isIssue ? '#DC2626' : '#2563EB'}>
          <animateMotion
            dur={isIssue ? '2.6s' : '3.6s'}
            repeatCount="indefinite"
            path={edgePath}
          />
        </circle>
      )}
    </>
  );
};
