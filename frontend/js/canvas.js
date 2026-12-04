/**
 * Smooth PointerEvent handwriting canvas supporting mouse, touch, and stylus.
 * Internal resolution: 280x280 (exact 10x multiple of MNIST 28x28) on pure white background.
 */
(function () {
  class DigitCanvas {
    constructor(canvasEl, onChange) {
      this.canvas = canvasEl;
      this.ctx = canvasEl.getContext("2d", { willReadFrequently: true });
      this.onChange = onChange || (() => {});
      this.width = 280;
      this.height = 280;
      this.canvas.width = this.width;
      this.canvas.height = this.height;

      this.isDrawing = false;
      this.activePointerId = null;
      this.points = [];
      this.undoStack = [];
      this.strokeCount = 0;
      this.firstStrokeAt = null;
      this.hasMoved = false;

      this._bindEvents();
      this.clear(false);
    }

    _resetSurface() {
      this.ctx.save();
      this.ctx.fillStyle = "#FFFFFF";
      this.ctx.fillRect(0, 0, this.width, this.height);
      this.ctx.restore();
    }

    _getCoords(evt) {
      const rect = this.canvas.getBoundingClientRect();
      const scaleX = this.width / rect.width;
      const scaleY = this.height / rect.height;
      return {
        x: Math.max(0, Math.min(this.width, (evt.clientX - rect.left) * scaleX)),
        y: Math.max(0, Math.min(this.height, (evt.clientY - rect.top) * scaleY)),
      };
    }

    _pushUndoState() {
      if (this.undoStack.length >= 20) {
        this.undoStack.shift();
      }
      this.undoStack.push({
        imageData: this.ctx.getImageData(0, 0, this.width, this.height),
        strokeCount: this.strokeCount,
        firstStrokeAt: this.firstStrokeAt,
      });
    }

    _configureStroke() {
      this.ctx.lineCap = "round";
      this.ctx.lineJoin = "round";
      this.ctx.strokeStyle = "#111827";
      this.ctx.fillStyle = "#111827";
      this.ctx.lineWidth = 18;
    }

    _bindEvents() {
      this.canvas.addEventListener("pointerdown", (e) => {
        if (e.button !== undefined && e.button !== 0 && e.pointerType === "mouse") return;
        e.preventDefault();
        if (window.MarioAudio) window.MarioAudio.unlockIfNeeded();

        this._pushUndoState();
        this.canvas.setPointerCapture(e.pointerId);
        this.activePointerId = e.pointerId;
        this.isDrawing = true;
        this.hasMoved = false;

        if (!this.firstStrokeAt) {
          this.firstStrokeAt = performance.now();
        }
        const pt = this._getCoords(e);
        this.points = [pt];

        this._configureStroke();
        this.ctx.beginPath();
        this.ctx.arc(pt.x, pt.y, this.ctx.lineWidth / 2, 0, Math.PI * 2);
        this.ctx.fill();
      });

      this.canvas.addEventListener("pointermove", (e) => {
        if (!this.isDrawing || e.pointerId !== this.activePointerId) return;
        e.preventDefault();
        const pt = this._getCoords(e);
        this.points.push(pt);
        this.hasMoved = true;

        this._configureStroke();
        const len = this.points.length;
        if (len >= 3) {
          const p0 = this.points[len - 3];
          const p1 = this.points[len - 2];
          const p2 = this.points[len - 1];
          const mid1x = (p0.x + p1.x) / 2;
          const mid1y = (p0.y + p1.y) / 2;
          const mid2x = (p1.x + p2.x) / 2;
          const mid2y = (p1.y + p2.y) / 2;
          this.ctx.beginPath();
          this.ctx.moveTo(mid1x, mid1y);
          this.ctx.quadraticCurveTo(p1.x, p1.y, mid2x, mid2y);
          this.ctx.stroke();
        } else if (len === 2) {
          this.ctx.beginPath();
          this.ctx.moveTo(this.points[0].x, this.points[0].y);
          this.ctx.lineTo(pt.x, pt.y);
          this.ctx.stroke();
        }
      });

      const finishStroke = (e) => {
        if (!this.isDrawing || e.pointerId !== this.activePointerId) return;
        this.isDrawing = false;
        this.activePointerId = null;
        if (this.points.length >= 2) {
          const pLast = this.points[this.points.length - 1];
          const pPrev = this.points[this.points.length - 2];
          this._configureStroke();
          this.ctx.beginPath();
          this.ctx.moveTo((pPrev.x + pLast.x) / 2, (pPrev.y + pLast.y) / 2);
          this.ctx.lineTo(pLast.x, pLast.y);
          this.ctx.stroke();
        }
        this.strokeCount += 1;
        this.points = [];
        this.onChange(this.getStatus());
      };

      this.canvas.addEventListener("pointerup", finishStroke);
      this.canvas.addEventListener("pointercancel", finishStroke);
    }

    hasInk() {
      const data = this.ctx.getImageData(0, 0, this.width, this.height).data;
      let darkPixels = 0;
      for (let i = 0; i < data.length; i += 4) {
        if (data[i] < 220 || data[i + 1] < 220 || data[i + 2] < 220) {
          darkPixels += 1;
          if (darkPixels >= 18) return true;
        }
      }
      return false;
    }

    undo() {
      if (this.undoStack.length === 0) return false;
      const prev = this.undoStack.pop();
      this.ctx.putImageData(prev.imageData, 0, 0);
      this.strokeCount = prev.strokeCount;
      this.firstStrokeAt = prev.firstStrokeAt;
      this.onChange(this.getStatus());
      return true;
    }

    clear(notify = true) {
      this._resetSurface();
      this.undoStack = [];
      this.points = [];
      this.strokeCount = 0;
      this.firstStrokeAt = null;
      this.isDrawing = false;
      if (notify) this.onChange(this.getStatus());
    }

    getStatus() {
      return {
        hasInk: this.hasInk(),
        canUndo: this.undoStack.length > 0,
        strokeCount: this.strokeCount,
      };
    }

    exportPayload() {
      const duration = this.firstStrokeAt ? Math.round(performance.now() - this.firstStrokeAt) : 0;
      return {
        image_data: this.canvas.toDataURL("image/png"),
        stroke_count: this.strokeCount,
        draw_duration_ms: duration,
      };
    }
  }

  window.DigitCanvas = DigitCanvas;
})();
