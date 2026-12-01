"use client";

import React, { useState } from "react";
import { Trash2, Edit3, RotateCcw, AlertTriangle, X } from "lucide-react";

interface DeleteButtonProps {
  onClick: () => void;
  title?: string;
  compact?: boolean;
  label?: string;
}

export function DeleteButton({
  onClick,
  title = "Move to Recycle Bin",
  compact = false,
  label = "Delete",
}: DeleteButtonProps) {
  return (
    <button
      type="button"
      title={title}
      aria-label={title}
      onClick={(e) => {
        e.stopPropagation();
        onClick();
      }}
      className={`inline-flex items-center gap-1 rounded-lg border border-rose-500/35 bg-rose-500/10 text-rose-500 hover:bg-rose-500/20 hover:border-rose-500/60 transition font-medium shrink-0 ${
        compact ? "px-2 py-1 text-[11px]" : "px-2.5 py-1.5 text-xs"
      }`}
    >
      <Trash2 className="w-3.5 h-3.5 shrink-0" />
      <span className={compact ? "hidden sm:inline" : ""}>{label}</span>
    </button>
  );
}

interface EditButtonProps {
  onClick: () => void;
  title?: string;
  compact?: boolean;
}

export function EditButton({ onClick, title = "Edit", compact = false }: EditButtonProps) {
  return (
    <button
      type="button"
      title={title}
      aria-label={title}
      onClick={(e) => {
        e.stopPropagation();
        onClick();
      }}
      className={`inline-flex items-center gap-1 rounded-lg btn-secondary transition font-medium shrink-0 ${
        compact ? "px-2 py-1 text-[11px]" : "px-2.5 py-1.5 text-xs"
      }`}
    >
      <Edit3 className="w-3.5 h-3.5 shrink-0" />
      <span className={compact ? "hidden sm:inline" : ""}>Edit</span>
    </button>
  );
}

export interface PendingDeleteTarget {
  id: string;
  item_type: string;
  name: string;
  description?: string;
  bulkItems?: Array<{ id: string; item_type: string; name: string }>;
}

interface ConfirmDeleteModalProps {
  target: PendingDeleteTarget | null;
  onCancel: () => void;
  onConfirm: (options: { deleteHistory: boolean }) => Promise<void>;
}

export function ConfirmDeleteModal({ target, onCancel, onConfirm }: ConfirmDeleteModalProps) {
  const [deleteHistory, setDeleteHistory] = useState(false);
  const [extraConfirm, setExtraConfirm] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  if (!target) return null;

  const isStudyPlan = target.item_type === "study_plan";
  const isBulk = Boolean(target.bulkItems && target.bulkItems.length > 0);
  const confirmDisabled = submitting || (isStudyPlan && deleteHistory && !extraConfirm);

  const handleConfirm = async () => {
    setSubmitting(true);
    try {
      await onConfirm({ deleteHistory: isStudyPlan ? deleteHistory : false });
      setDeleteHistory(false);
      setExtraConfirm(false);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="w-full max-w-md card-surface p-6 space-y-4 shadow-2xl">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-rose-500/15 text-rose-500 flex items-center justify-center shrink-0">
              <AlertTriangle className="w-5 h-5" />
            </div>
            <div>
              <h3 className="font-semibold text-sm">
                {isBulk ? `Delete ${target.bulkItems!.length} Selected Items?` : `Delete ${target.name}?`}
              </h3>
              <p className="text-xs text-muted">Move to Recycle Bin (30-day recovery)</p>
            </div>
          </div>
          <button type="button" onClick={onCancel} className="p-1 rounded-lg btn-secondary border-0">
            <X className="w-4 h-4" />
          </button>
        </div>

        <p className="text-xs text-muted leading-relaxed">
          {target.description ||
            (isBulk
              ? `Are you sure you want to move ${target.bulkItems!.length} selected item(s) to the Recycle Bin? Unselected items will remain untouched.`
              : `Are you sure you want to move "${target.name}" to the Recycle Bin? Future reminders and scheduled alerts for this item will be cancelled, while completed Work History is preserved.`)}
        </p>

        {isStudyPlan && (
          <div className="p-3 rounded-xl surface-sub space-y-2 text-xs">
            <label className="flex items-start gap-2 cursor-pointer">
              <input
                type="radio"
                name="studyDeleteMode"
                checked={!deleteHistory}
                onChange={() => {
                  setDeleteHistory(false);
                  setExtraConfirm(false);
                }}
                className="mt-0.5"
              />
              <span>
                <strong>Option A (Recommended):</strong> Delete active study plan &amp; future schedule only. Preserve completed Work History.
              </span>
            </label>
            <label className="flex items-start gap-2 cursor-pointer text-rose-500">
              <input
                type="radio"
                name="studyDeleteMode"
                checked={deleteHistory}
                onChange={() => setDeleteHistory(true)}
                className="mt-0.5"
              />
              <span>
                <strong>Option B:</strong> Delete study plan AND related Work History records.
              </span>
            </label>
            {deleteHistory && (
              <label className="flex items-center gap-2 pl-5 pt-1 text-[11px] text-rose-500 font-medium">
                <input
                  type="checkbox"
                  checked={extraConfirm}
                  onChange={(e) => setExtraConfirm(e.target.checked)}
                />
                I understand completed study history for this plan will be permanently removed.
              </label>
            )}
          </div>
        )}

        <div className="flex justify-end gap-2 pt-1">
          <button type="button" onClick={onCancel} className="px-4 py-2 rounded-xl btn-secondary text-xs font-medium">
            Cancel
          </button>
          <button
            type="button"
            disabled={confirmDisabled}
            onClick={handleConfirm}
            className="px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-xs font-medium disabled:opacity-50"
          >
            {submitting ? "Deleting..." : "Move to Recycle Bin"}
          </button>
        </div>
      </div>
    </div>
  );
}

interface UndoToastProps {
  items: Array<{ id: string; item_type: string; name: string }> | null;
  onUndo: () => Promise<void>;
  onDismiss: () => void;
}

export function UndoToast({ items, onUndo, onDismiss }: UndoToastProps) {
  const [undoing, setUndoing] = useState(false);
  if (!items || items.length === 0) return null;

  const label =
    items.length === 1
      ? `"${items[0].name}" moved to Recycle Bin.`
      : `${items.length} items moved to Recycle Bin.`;

  return (
    <div className="fixed bottom-5 right-5 z-50 card-surface px-4 py-3 shadow-2xl border-rose-500/30 flex items-center gap-3 max-w-md">
      <span className="text-xs font-medium">{label}</span>
      <button
        type="button"
        disabled={undoing}
        onClick={async () => {
          setUndoing(true);
          try {
            await onUndo();
          } finally {
            setUndoing(false);
          }
        }}
        className="px-2.5 py-1 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium flex items-center gap-1 shrink-0"
      >
        <RotateCcw className="w-3 h-3" /> {undoing ? "Restoring..." : "Undo"}
      </button>
      <button type="button" onClick={onDismiss} className="text-muted hover:opacity-80">
        <X className="w-3.5 h-3.5" />
      </button>
    </div>
  );
}

interface BulkActionBarProps {
  totalCount: number;
  selectedCount: number;
  onSelectAll: () => void;
  onDeselectAll: () => void;
  onDeleteSelected: () => void;
}

export function BulkActionBar({
  totalCount,
  selectedCount,
  onSelectAll,
  onDeselectAll,
  onDeleteSelected,
}: BulkActionBarProps) {
  if (totalCount === 0) return null;
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-xl surface-sub text-xs">
      <div className="flex items-center gap-2">
        <span className="text-muted">{selectedCount} selected</span>
        <button type="button" onClick={onSelectAll} className="px-2 py-1 rounded btn-secondary text-[11px]">
          Select All
        </button>
        {selectedCount > 0 && (
          <button type="button" onClick={onDeselectAll} className="px-2 py-1 rounded btn-secondary text-[11px]">
            Deselect All
          </button>
        )}
      </div>
      {selectedCount > 0 && (
        <DeleteButton onClick={onDeleteSelected} label={`Delete Selected (${selectedCount})`} compact={false} />
      )}
    </div>
  );
}
