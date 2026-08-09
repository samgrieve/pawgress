/**
 * Photos attached to a medication or a dose.
 *
 * Uploads land on local disk immediately (see `api.uploadPhoto`) and sync to
 * the household's Immich album in the background — nothing here waits on
 * that sync, so a slow or unconfigured Immich never blocks the upload.
 */

import { useRef, useState } from "react";

import { api } from "../api/client";
import type { Photo, PhotoAttachableType } from "../api/types";
import { useToast } from "./Toast";

export function PhotoUploader({
  attachableType,
  attachableId,
  petId,
  photos,
  onChanged,
}: {
  attachableType: PhotoAttachableType;
  attachableId: number;
  petId?: number;
  photos: Photo[];
  onChanged: () => void;
}) {
  const toast = useToast();
  const inputRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);

  const upload = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setBusy(true);
    try {
      for (const file of Array.from(files)) {
        await api.uploadPhoto(attachableType, attachableId, file, petId);
      }
      onChanged();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not upload that photo", "error");
    } finally {
      setBusy(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  };

  const remove = async (photo: Photo) => {
    try {
      await api.deletePhoto(photo.id);
      onChanged();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not delete that photo", "error");
    }
  };

  return (
    <div className="field">
      <span className="field__label">Photos</span>

      {photos.length > 0 && (
        <div className="photo-grid" style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 8 }}>
          {photos.map((photo) => (
            <div key={photo.id} style={{ position: "relative" }}>
              <img
                src={photo.url}
                alt=""
                style={{
                  width: 84,
                  height: 84,
                  objectFit: "cover",
                  borderRadius: 8,
                  display: "block",
                }}
              />
              <button
                type="button"
                className="btn btn--danger btn--small"
                aria-label="Delete photo"
                onClick={() => remove(photo)}
                style={{
                  position: "absolute",
                  top: -6,
                  right: -6,
                  width: 24,
                  height: 24,
                  padding: 0,
                  lineHeight: "24px",
                  borderRadius: "50%",
                }}
              >
                ×
              </button>
              {!photo.immich_synced && (
                <span className="field__hint" style={{ display: "block", fontSize: "0.7rem" }}>
                  syncing…
                </span>
              )}
            </div>
          ))}
        </div>
      )}

      <input
        ref={inputRef}
        type="file"
        accept="image/*"
        multiple
        capture="environment"
        disabled={busy}
        onChange={(e) => upload(e.target.files)}
      />
    </div>
  );
}
