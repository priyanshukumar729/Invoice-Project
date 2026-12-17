import React, { useEffect, useRef, useState } from "react";

export default function PdfViewerPane({
  extracted,
  currentPage,
  onPageChange,
  activeBboxField,
}) {
  const imgRef = useRef(null);
  const [boxStyle, setBoxStyle] = useState(null);

  const computeBox = () => {
    const img = imgRef.current;
    if (!extracted || !activeBboxField || !img) {
      setBoxStyle(null);
      return;
    }
    const bbox = extracted[activeBboxField]?.bbox;
    if (!bbox || bbox.page !== currentPage || !img.clientWidth) {
      setBoxStyle(null);
      return;
    }
    const scaleX = img.clientWidth / bbox.page_width;
    const scaleY = img.clientHeight / bbox.page_height;
    const pad = 4;
    setBoxStyle({
      left: `${Math.max(0, bbox.x0 * scaleX - pad)}px`,
      top: `${Math.max(0, bbox.y0 * scaleY - pad)}px`,
      width: `${Math.max(24, (bbox.x1 - bbox.x0) * scaleX + pad * 2)}px`,
      height: `${Math.max(16, (bbox.y1 - bbox.y0) * scaleY + pad * 2)}px`,
    });
  };

  useEffect(() => {
    computeBox();
    window.addEventListener("resize", computeBox);
    return () => window.removeEventListener("resize", computeBox);
  }, [extracted, currentPage, activeBboxField]);

  return (
    <div className="card pdf-pane">
      <div className="pane-header">
        <div>
          <h2>Source PDF Reference (Optional)</h2>
          <span className="muted-small">
            {extracted ? extracted.pdf_filename : "No PDF loaded"}
          </span>
        </div>
        <div className="pdf-toolbar">
          <button
            type="button"
            className="btn btn-xs"
            disabled={!extracted || currentPage <= 1}
            onClick={() => onPageChange(currentPage - 1)}
          >
            &lsaquo;
          </button>
          <span className="muted-small">
            {extracted ? `Page ${currentPage} / ${extracted.page_count}` : "0 / 0"}
          </span>
          <button
            type="button"
            className="btn btn-xs"
            disabled={!extracted || currentPage >= extracted.page_count}
            onClick={() => onPageChange(currentPage + 1)}
          >
            &rsaquo;
          </button>
          {boxStyle && activeBboxField && (
            <span className="highlight-pill">
              Highlighted: {activeBboxField.replaceAll("_", " ")}
            </span>
          )}
        </div>
      </div>

      <div className="pdf-stage">
        {!extracted ? (
          <div className="empty-state">
            Upload an invoice PDF or select a PO number to preview the source document.
          </div>
        ) : (
          <div className="pdf-canvas-wrap">
            <img
              ref={imgRef}
              src={`/api/pdfs/${encodeURIComponent(extracted.pdf_id)}/page/${currentPage}`}
              alt="PDF Page Preview"
              onLoad={computeBox}
            />
            {boxStyle && <div className="pdf-highlight-box" style={boxStyle} />}
          </div>
        )}
      </div>
    </div>
  );
}
