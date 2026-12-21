"""Virtual thumbnail layouts. Grid uses arithmetic, Masonry indexes each column by bottom edge."""
from bisect import bisect_right
from heapq import heapreplace

from PySide6.QtCore import QItemSelection, QModelIndex, QRect, QSize, Qt, Signal
from PySide6.QtGui import QPainter, QRegion
from PySide6.QtWidgets import QApplication, QAbstractItemView, QStyle, QStyleOptionViewItem
from filevoyager.clipboard import CutItemDelegate


GAP = 6


class GridDelegate(CutItemDelegate):
    def updateEditorGeometry(self, editor, option, index):
        editor.setGeometry(option.rect.adjusted(0, option.rect.height() - self.parent().caption, 0, 0))

    def paint(self, painter, option, index):
        self.initStyleOption(option, index)
        selected = option.state & QStyle.StateFlag.State_Selected
        palette = option.palette
        bounds = option.rect
        if selected:
            painter.fillRect(bounds, palette.highlight())
        image = bounds.adjusted(0, 0, 0, -self.parent().caption)
        icon = index.model().thumbnail_decoration(index)
        if icon is not None:
            mode = icon.Mode.Normal if option.state & QStyle.StateFlag.State_Enabled else icon.Mode.Disabled
            icon.paint(painter, image, Qt.AlignmentFlag.AlignCenter, mode)
        painter.setPen(palette.highlightedText().color() if selected else palette.text().color())
        label = bounds.adjusted(2, image.height(), -2, 0)
        text = option.fontMetrics.elidedText(option.text, Qt.TextElideMode.ElideMiddle, label.width())
        painter.drawText(label, Qt.AlignmentFlag.AlignCenter, text)
        if option.state & QStyle.StateFlag.State_HasFocus:
            # Use the caption so the focus cue stays visible against any photo.
            cue = palette.highlightedText() if selected else palette.accent()
            painter.fillRect(bounds.left(), label.top(), 2, label.height(), cue)


class ThumbnailGrid(QAbstractItemView):
    viewportChanged = Signal()
    layoutReady = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.layout_complete = False
        self.masonry = False
        self.count = 0
        self.columns = []
        self.tiles = []
        self.extent = 0
        self.caption = self.fontMetrics().height() + 6
        self.setVerticalScrollMode(self.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSelectionMode(self.SelectionMode.ExtendedSelection)
        self.setSelectionBehavior(self.SelectionBehavior.SelectRows)
        self.setEditTriggers(self.EditTrigger.NoEditTriggers)
        self.setItemDelegate(GridDelegate(self))
        self.set_thumbnail_size(128)

    def set_thumbnail_size(self, size):
        if self.iconSize().width() == size:
            return
        self.setIconSize(QSize(size, size))
        self.scheduleDelayedItemsLayout()

    def setModel(self, model):
        super().setModel(model)
        model.dimensionsChanged.connect(self.scheduleDelayedItemsLayout)
        model.rowsInserted.connect(self.rows_changed)
        model.rowsRemoved.connect(self.rows_changed)
        model.layoutChanged.connect(self.scheduleDelayedItemsLayout)

    def rows_changed(self, parent, first, last):
        if parent == self.rootIndex():
            self.layout_complete = False
            self.scheduleDelayedItemsLayout()

    def setRootIndex(self, index):
        if index == self.rootIndex():
            return
        self.count = 0
        self.layout_complete = False
        super().setRootIndex(index)
        self.scheduleDelayedItemsLayout()

    def doItemsLayout(self):
        super().doItemsLayout()
        bar = self.verticalScrollBar()
        offset = bar.value()
        at_end = offset and offset == bar.maximum()
        visible = self.visible_rows() if offset and self.count else []
        if visible:
            anchor = visible[0]
            delta = self.tile(anchor).top() - offset

        self.count = self.model().rowCount(self.rootIndex()) if self.rootIndex().isValid() else 0
        width = max(1, self.viewport().width())
        self.ncols = max(1, round((width + GAP) / (self.iconSize().width() + GAP)))
        self.width_px = (width + GAP) // self.ncols - GAP
        self.left = (width + GAP - (self.width_px + GAP) * self.ncols) // 2
        self.caption = self.fontMetrics().height() + 6
        self.pitch = self.width_px * 3 // 4 + self.caption + GAP
        self.tiles = []
        self.columns = []
        if self.masonry and self.count and (self.model().ratios or self.model().video_ratios):
            self.layout_columns()
        else:
            self.extent = ((self.count + self.ncols - 1) // self.ncols) * self.pitch - GAP
        self.updateGeometries()
        if at_end:
            bar.setValue(bar.maximum())
        elif visible and anchor < self.count:
            bar.setValue(self.tile(anchor).top() - delta)
        self.updateEditorGeometries()
        self.layout_complete = True
        self.viewport().update()
        self.viewportChanged.emit()
        self.layoutReady.emit()

    def layout_columns(self):
        # The heap compares column numbers second, giving left-to-right ties.
        heights = [(0, col) for col in range(self.ncols)]
        self.columns = [[] for _ in heights]
        for row, ratio in enumerate(self.model().tile_ratios(self.rootIndex())):
            y, col = heights[0]
            height = self.pitch - GAP if ratio is None else max(1, round(self.width_px / ratio)) + self.caption
            self.tiles.append((col, y, height))
            self.columns[col].append((y + height, row))
            heapreplace(heights, (y + height + GAP, col))
        self.extent = max(heights)[0] - GAP

    def tile(self, row):
        if self.tiles:
            col, top, height = self.tiles[row]
        else:
            line, col = divmod(row, self.ncols)
            top, height = line * self.pitch, self.pitch - GAP
        return QRect(self.left + col * (self.width_px + GAP), top, self.width_px, height)

    def visible_rows(self, margin=0):
        if not self.count:
            return []
        top = max(0, self.verticalOffset() - margin)
        bottom = self.verticalOffset() + self.viewport().height() + margin
        if not self.tiles:
            first = (top + GAP) // self.pitch * self.ncols
            return range(first, min(self.count, ((bottom + self.pitch - 1) // self.pitch) * self.ncols))
        rows = []
        for column in self.columns:
            start = bisect_right(column, (top, self.count))
            for pos in range(start, len(column)):
                row = column[pos][1]
                if self.tiles[row][1] >= bottom:
                    break
                rows.append(row)
        return sorted(rows)

    def candidate_rows(self, limit=128):
        self.executeDelayedItemsLayout()
        visible = list(self.visible_rows())
        seen = set(visible)
        if len(visible) >= limit:
            return visible
        return (visible + [row for row in self.visible_rows(self.pitch) if row not in seen])[:limit]

    def indexAt(self, point):
        self.executeDelayedItemsLayout()
        if not self.count:
            return QModelIndex()
        y = point.y() + self.verticalOffset()
        col = (point.x() - self.left) // (self.width_px + GAP)
        if not 0 <= col < self.ncols:
            return QModelIndex()
        if self.tiles:
            column = self.columns[col]
            pos = bisect_right(column, (y, self.count))
            if pos == len(column):
                return QModelIndex()
            row = column[pos][1]
        else:
            row = y // self.pitch * self.ncols + col
        if 0 <= row < self.count and self.tile(row).contains(point.x(), y):
            return self.model().index(row, 0, self.rootIndex())
        return QModelIndex()

    def visualRect(self, index):
        if index.isValid() and index.row() < self.count and index.parent() == self.rootIndex():
            return self.tile(index.row()).translated(0, -self.verticalOffset())
        return QRect()

    def verticalOffset(self):
        return self.verticalScrollBar().value()

    def horizontalOffset(self):
        return 0

    def isIndexHidden(self, index):
        return False

    def updateGeometries(self):
        bar = self.verticalScrollBar()
        height = self.viewport().height()
        bar.setPageStep(height)
        bar.setSingleStep(48)
        bar.setRange(0, max(0, self.extent - height))

    def resizeEvent(self, event):
        self.scheduleDelayedItemsLayout()

    def scrollContentsBy(self, dx, dy):
        self.viewport().update()
        self.viewportChanged.emit()

    def scrollTo(self, index, hint=QAbstractItemView.ScrollHint.EnsureVisible):
        self.executeDelayedItemsLayout()
        rect = self.visualRect(index)
        if not rect.isValid():
            return
        height = self.viewport().height()
        if hint == self.ScrollHint.PositionAtCenter:
            delta = rect.center().y() - height // 2
        elif hint == self.ScrollHint.PositionAtBottom:
            delta = rect.bottom() + 1 - height
        elif hint == self.ScrollHint.PositionAtTop or rect.top() < 0:
            delta = rect.top()
        else:
            delta = max(0, rect.bottom() + 1 - height)
        self.verticalScrollBar().setValue(self.verticalOffset() + delta)

    def moveCursor(self, action, modifiers):
        self.executeDelayedItemsLayout()
        if not self.count:
            return QModelIndex()
        row = self.currentIndex().row()
        move = self.CursorAction
        if row < 0 or action == move.MoveHome:
            row = 0
        elif action == move.MoveEnd:
            row = self.count - 1
        elif action in (move.MoveNext, move.MoveRight, move.MovePrevious, move.MoveLeft):
            row += 1 if action in (move.MoveNext, move.MoveRight) else -1
        else:
            step = 1 if action in (move.MoveDown, move.MovePageDown) else -1
            page = action in (move.MovePageDown, move.MovePageUp)
            if self.tiles:
                col, y, height = self.tiles[row]
                column = self.columns[col]
                target = y + step * self.viewport().height() if page else (y + height if step > 0 else y - GAP - 1)
                row = column[min(len(column) - 1, bisect_right(column, (target, self.count)))][1]
            else:
                row += step * self.ncols * (max(1, self.viewport().height() // self.pitch) if page else 1)
        return self.model().index(max(0, min(row, self.count - 1)), 0, self.rootIndex())

    def setSelection(self, rect, flags):
        selection = QItemSelection()
        if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier:
            first, last = sorted((self.indexAt(rect.topLeft()), self.indexAt(rect.bottomRight())),
                                 key=lambda index: index.row())
            if first.isValid():
                selection.select(first, last)
        else:
            bounds = rect.normalized().translated(0, self.verticalOffset())
            for row in self.visible_rows():
                if bounds.intersects(self.tile(row)):
                    index = self.model().index(row, 0, self.rootIndex())
                    selection.select(index, index)
        self.selectionModel().select(selection, flags)

    def visualRegionForSelection(self, selection):
        return QRegion(self.viewport().rect())

    def paintEvent(self, event):
        self.executeDelayedItemsLayout()
        painter = QPainter(self.viewport())
        option = QStyleOptionViewItem()
        self.initViewItemOption(option)
        base = option.state & ~QStyle.StateFlag.State_HasFocus
        focused = self.currentIndex().row() if self.hasFocus() else -1
        for row in self.visible_rows():
            option.rect = self.tile(row).translated(0, -self.verticalOffset())
            if not event.rect().intersects(option.rect):
                continue
            index = self.model().index(row, 0, self.rootIndex())
            option.state = base
            if row == focused:
                option.state |= QStyle.StateFlag.State_HasFocus
            if self.selectionModel().isSelected(index):
                option.state |= QStyle.StateFlag.State_Selected
            self.itemDelegate().paint(painter, option, index)
        painter.end()
