"""Purpose: show a picture with soft, see-through edges on a Mac's desktop.

tkinter makes a clear window; the picture is a layer on top of it, in the
full sharpness of a Retina screen. Clicks on clear parts go to whatever is
behind.
"""
import tkinter as tk

import numpy as np
from AppKit import (NSApp, NSApplication,
                    NSApplicationActivationPolicyAccessory, NSColor, NSFont,
                    NSFontAttributeName, NSForegroundColorAttributeName,
                    NSGraphicsContext, NSLineBreakByTruncatingTail,
                    NSLineBreakByWordWrapping, NSMutableParagraphStyle,
                    NSParagraphStyleAttributeName, NSStatusWindowLevel,
                    NSStringDrawingTruncatesLastVisibleLine,
                    NSStringDrawingUsesLineFragmentOrigin,
                    NSTextAlignmentRight, NSView, NSViewHeightSizable,
                    NSViewWidthSizable,
                    NSWindowCollectionBehaviorCanJoinAllSpaces,
                    NSWindowCollectionBehaviorFullScreenAuxiliary,
                    NSWindowCollectionBehaviorStationary)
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
   """Purpose: lie over tkinter's window and leave the mouse to it."""

   def hitTest_(self, point):
      """Purpose: say that no click is for this."""
      return None


class Glass:
   """Purpose: a window on top of all others, as clear as its picture."""

   def __init__(self, title: str, parent=None, through=False):
      """Purpose: make the window; clicks can go straight through it."""
      self.unit = sharp_scale()  # pixels in one step of the mouse or a window
      self.root = parent or tk.Tk()
      if not parent:
         self.root.withdraw()
         # ----- No picture in the Dock and no menu bar of its own
         NSApplication.sharedApplication().setActivationPolicy_(
            NSApplicationActivationPolicyAccessory)
      self.top = tk.Toplevel(self.root, background="systemTransparent")
      # ----- A click on it must not take the keyboard from the user's app
      self.top.tk.call("::tk::unsupported::MacWindowStyle", "style",
                       self.top, "help", "noActivates")
      self.top.attributes("-transparent", True)
      # ----- The name is the only way from tkinter's window to macOS's
      name = f"cosmo {id(self)}"
      self.top.title(name)
      self.top.update()
      self.window = next(w for w in NSApp.windows() if w.title() == name)
      self.top.title(title)
      self.window.setOpaque_(False)
      self.window.setHasShadow_(False)
      self.window.setBackgroundColor_(NSColor.clearColor())
      self.window.setLevel_(NSStatusWindowLevel)
      self.window.setCollectionBehavior_(EVERYWHERE)
      if through:
         self.window.setIgnoresMouseEvents_(True)
      behind = self.window.contentView()
      view = Picture.alloc().initWithFrame_(behind.bounds())
      view.setAutoresizingMask_(NSViewWidthSizable | NSViewHeightSizable)
      self.layer = CALayer.layer()
      self.layer.setContentsScale_(self.unit)
      view.setLayer_(self.layer)
      view.setWantsLayer_(True)
      behind.addSubview_(view)

   def screen(self) -> tuple:
      """Purpose: return the right and bottom end of the main screen."""
      return (self.top.winfo_screenwidth()*self.unit,
              self.top.winfo_screenheight()*self.unit)

   def place(self, left: int, top: int, width: int, height: int):
      """Purpose: set its place and size on the screen, given in pixels."""
      left, top, width, height = (round(side/self.unit)
                                  for side in (left, top, width, height))
      self.top.geometry(f"{max(width, 1)}x{max(height, 1)}+{left}+{top}")
      self.top.update_idletasks()

   def show(self, canvas: Canvas, corner=None, strength=255):
      """Purpose: make a canvas the look of this window."""
      CATransaction.begin()
      CATransaction.setDisableActions_(True)      # no slow blend
      self.layer.setContents_(CGBitmapContextCreateImage(canvas.context))
      self.layer.setOpacity_(strength/255)
      CATransaction.commit()

   def reveal(self):
      """Purpose: show it without taking the keyboard."""
      self.window.orderFrontRegardless()

   def hide(self):
      """Purpose: take it off the screen."""
      self.window.orderOut_(None)


def font(name: str, height: int, weight: int):
   """Purpose: open the system's font; macOS fills in other scripts."""
   return NSFont.systemFontOfSize_weight_(
      height, SEMIBOLD if weight >= 600 else REGULAR)
