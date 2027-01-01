"""Purpose: show a picture with soft, see-through edges on a Mac's desktop.

A panel of macOS shows it, in the full sharpness of a Retina screen. Clicks
on it do not take the keyboard from the user's app, and clicks on its clear
parts go to whatever is behind. A hidden tkinter window is told about the
mouse, because the rest of the app uses tkinter.
"""
import collections
import tkinter as tk

import numpy as np
import objc
from AppKit import (NSApplication, NSApplicationActivationPolicyAccessory,
                    NSBackingStoreBuffered, NSColor, NSFont,
                    NSFontAttributeName, NSForegroundColorAttributeName,
                    NSGraphicsContext, NSLineBreakByTruncatingTail,
                    NSLineBreakByWordWrapping, NSMakeRect,
                    NSMutableParagraphStyle, NSPanel,
                    NSParagraphStyleAttributeName, NSScreen,
                    NSStatusWindowLevel,
                    NSStringDrawingTruncatesLastVisibleLine,
                    NSStringDrawingUsesLineFragmentOrigin,
                    NSTextAlignmentRight, NSTrackingActiveAlways,
                    NSTrackingArea, NSTrackingInVisibleRect,
                    NSTrackingMouseEnteredAndExited, NSTrackingMouseMoved,
                    NSView, NSWindowCollectionBehaviorCanJoinAllSpaces,
                    NSWindowCollectionBehaviorFullScreenAuxiliary,
                    NSWindowCollectionBehaviorStationary,
                    NSWindowStyleMaskBorderless,
                    NSWindowStyleMaskNonactivatingPanel)
from Foundation import NSAttributedString
from Quartz import (CALayer, CATransaction, CGBitmapContextCreate,
                    CGBitmapContextCreateImage, CGColorSpaceCreateDeviceRGB,
                    CGContextScaleCTM, CGContextTranslateCTM,
                    kCGBitmapByteOrder32Little,
                    kCGImageAlphaPremultipliedFirst)

from on_mac.screen import sharp_scale

__all__ = ["RIGHT_BUTTON", "Canvas", "Glass", "font", "sharp_scale"]

# ----- Tk 9 counts the right button like everybody else
RIGHT_BUTTON = 3 if tk.TkVersion >= 9 else 2
SEMIBOLD, REGULAR = 0.3, 0.0
MOUSE_MS = 20                # soon enough to drag him smoothly
EVERYWHERE = (NSWindowCollectionBehaviorCanJoinAllSpaces
              | NSWindowCollectionBehaviorStationary
              | NSWindowCollectionBehaviorFullScreenAuxiliary)


class Canvas:
   """Purpose: a picture in memory that can be shown and written on."""

   def __init__(self, width: int, height: int):
      self.size = (width, height)
      memory = bytearray(width*height*4)
      # ----- Blue, green, red, alpha; colours already scaled by alpha
      self.pixels = np.frombuffer(memory, np.uint8).reshape(height, width, 4)
      self.context = CGBitmapContextCreate(
         memory, width, height, 8, width*4, CGColorSpaceCreateDeviceRGB(),
         kCGImageAlphaPremultipliedFirst | kCGBitmapByteOrder32Little)
      # ----- Count from the top, as everything here does
      CGContextTranslateCTM(self.context, 0, height)
      CGContextScaleCTM(self.context, 1, -1)

   def write(self, text: str, font, colour: tuple, box: tuple, wrap=True):
      """Purpose: put text in (left, top, right, bottom), on a solid part."""
      left, top, right, bottom = box
      style = NSMutableParagraphStyle.alloc().init()
      style.setLineBreakMode_(NSLineBreakByWordWrapping if wrap
                              else NSLineBreakByTruncatingTail)
      if not wrap:                      # one line, at the right, centred
         style.setAlignment_(NSTextAlignmentRight)
      ink = NSColor.colorWithDeviceRed_green_blue_alpha_(
         *(part/255 for part in colour), 1)
      line = NSAttributedString.alloc().initWithString_attributes_(
         text, {NSFontAttributeName: font,
                NSForegroundColorAttributeName: ink,
                NSParagraphStyleAttributeName: style})
      if not wrap:
         top += (bottom - top - line.size().height)/2
      NSGraphicsContext.saveGraphicsState()
      NSGraphicsContext.setCurrentContext_(
         NSGraphicsContext.graphicsContextWithCGContext_flipped_(
            self.context, True))
      line.drawWithRect_options_context_(
         ((left, top), (right - left, bottom - top)),
         NSStringDrawingUsesLineFragmentOrigin
         | NSStringDrawingTruncatesLastVisibleLine, None)
      NSGraphicsContext.restoreGraphicsState()

   def free(self):
      """Purpose: give the memory back; the picture is gone then."""
      self.context = self.pixels = None


class Picture(NSView):
   """Purpose: hold the picture and tell tkinter about the mouse."""

   def acceptsFirstMouse_(self, event) -> bool:
      """Purpose: take clicks although another app is in front."""
      return True

   def mouseDown_(self, event):
      self.tell(event, "<ButtonPress-1>")

   def mouseDragged_(self, event):
      self.tell(event, "<B1-Motion>")

   def mouseUp_(self, event):
      self.tell(event, "<ButtonRelease-1>")

   def rightMouseUp_(self, event):
      self.tell(event, f"<ButtonRelease-{RIGHT_BUTTON}>")

   def mouseMoved_(self, event):
      """Purpose: tell when the mouse comes onto what can be seen."""
      self.note(event, self.glass.is_solid(*self.spot(event)))

   def mouseExited_(self, event):
      self.note(event, False)

   @objc.python_method
   def note(self, event, inside: bool):
      """Purpose: tell tkinter once when the mouse comes or goes."""
      if inside != self.glass.inside:
         self.glass.inside = inside
         self.tell(event, "<Enter>" if inside else "<Leave>")

   @objc.python_method
   def spot(self, event) -> tuple:
      """Purpose: return where the mouse is, from the top left corner."""
      place = self.convertPoint_fromView_(event.locationInWindow(), None)
      return int(place.x), int(self.bounds().size.height - place.y)

   @objc.python_method
   def tell(self, event, what: str):
      """Purpose: keep one event of the mouse for tkinter.
      tkinter may not be called from here: it would lose track of which
      thread it runs in, and crash.
      """
      self.glass.events.append((what, self.spot(event),
                                self.glass.corner()))


class Glass:
   """Purpose: a window on top of all others, as clear as its picture."""

   def __init__(self, title: str, parent=None, through=False):
      """Purpose: make the window; clicks can go straight through it."""
      self.unit = sharp_scale()  # pixels in one step of the mouse or a window
      self.through = through
      self.root = parent or tk.Tk()
      if not parent:
         self.root.withdraw()
         # ----- No picture in the Dock and no menu bar of its own
         NSApplication.sharedApplication().setActivationPolicy_(
            NSApplicationActivationPolicyAccessory)
      self.top = tk.Toplevel(self.root)
      self.top.withdraw()
      self.inside = False         # the mouse is on him
      self.events = collections.deque()      # for tkinter
      self.pixels = None
      self.panel = (
         NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, 1, 1), NSWindowStyleMaskBorderless
            | NSWindowStyleMaskNonactivatingPanel, NSBackingStoreBuffered,
            False))
      self.panel.setTitle_(title)
      self.panel.setOpaque_(False)
      self.panel.setHasShadow_(False)
      self.panel.setBackgroundColor_(NSColor.clearColor())
      self.panel.setHidesOnDeactivate_(False)
      self.panel.setLevel_(NSStatusWindowLevel)
      self.panel.setCollectionBehavior_(EVERYWHERE)
      # ----- To set it at all, even to False, would end the clear parts'
      # ----- way of letting clicks through
      if through:
         self.panel.setIgnoresMouseEvents_(True)
      view = Picture.alloc().initWithFrame_(NSMakeRect(0, 0, 1, 1))
      view.glass = self
      view.addTrackingArea_(
         NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(
            view.bounds(), NSTrackingMouseEnteredAndExited
            | NSTrackingMouseMoved | NSTrackingActiveAlways
            | NSTrackingInVisibleRect, view, None))
      self.layer = CALayer.layer()
      self.layer.setContentsScale_(self.unit)
      view.setLayer_(self.layer)
      view.setWantsLayer_(True)
      self.panel.setContentView_(view)
      if not through:
         self._pass_on()

   def _pass_on(self):
      """Purpose: tell tkinter what the mouse has done."""
      while self.events:
         what, (x, y), (left, top) = self.events.popleft()
         self.top.event_generate(what, x=x, y=y, rootx=left + x,
                                 rooty=top + y)
      self.top.after(MOUSE_MS, self._pass_on)

   def is_solid(self, x: int, y: int) -> bool:
      """Purpose: tell whether anything is drawn at a place."""
      row, column = int(y*self.unit), int(x*self.unit)
      high, wide = self.pixels.shape[:2] if self.pixels is not None else (
         0, 0)
      return (0 <= row < high and 0 <= column < wide
              and bool(self.pixels[row, column, 3]))

   def screen(self) -> tuple:
      """Purpose: return the right and bottom end of the main screen."""
      size = NSScreen.screens()[0].frame().size
      return size.width*self.unit, size.height*self.unit

   def place(self, left: int, top: int, width: int, height: int):
      """Purpose: set its place and size on the screen, given in pixels."""
      left, top, width, height = (side/self.unit
                                  for side in (left, top, width, height))
      # ----- macOS counts from the bottom
      bottom = NSScreen.screens()[0].frame().size.height - top - height
      self.panel.setFrame_display_(NSMakeRect(left, bottom, width, height),
                                   True)
      if not self.through:
         self.reveal()

   def corner(self) -> tuple:
      """Purpose: return its left and top, in steps of the mouse."""
      frame = self.panel.frame()
      high = NSScreen.screens()[0].frame().size.height
      return (round(frame.origin.x),
              round(high - frame.origin.y - frame.size.height))

   def move(self, left: int, top: int):
      """Purpose: move it, in steps of the mouse."""
      high = NSScreen.screens()[0].frame().size.height
      self.panel.setFrameTopLeftPoint_((left, high - top))

   def show(self, canvas: Canvas, corner=None, strength=255):
      """Purpose: make a canvas the look of this window."""
      self.pixels = canvas.pixels
      CATransaction.begin()
      CATransaction.setDisableActions_(True)      # no slow blend
      self.layer.setContents_(CGBitmapContextCreateImage(canvas.context))
      self.layer.setOpacity_(strength/255)
      CATransaction.commit()

   def reveal(self):
      """Purpose: show it without taking the keyboard."""
      self.panel.orderFrontRegardless()

   def hide(self):
      """Purpose: take it off the screen."""
      self.panel.orderOut_(None)


def font(name: str, height: int, weight: int):
   """Purpose: open the system's font; macOS fills in other scripts."""
   return NSFont.systemFontOfSize_weight_(
      height, SEMIBOLD if weight >= 600 else REGULAR)
