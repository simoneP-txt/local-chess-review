package org.localchessreview.chessreview

import android.app.ActivityManager
import android.app.ApplicationExitInfo
import android.content.pm.ActivityInfo
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.LayerDrawable
import android.os.Build
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.webkit.JavascriptInterface
import android.webkit.WebView
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge
import androidx.core.content.edit
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat

private const val LAST_EXIT = "last-exit"

class MainActivity : TauriActivity() {
  private var webView: WebView? = null
  private val choices by lazy { getPreferences(MODE_PRIVATE) }

  /** The theme chosen in the pages; "system" and anything unknown follow the phone. */
  private val isDark: Boolean
    get() = when (choices.getString("theme", null)) {
      "dark" -> true
      "light" -> false
      else -> resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK == Configuration.UI_MODE_NIGHT_YES
    }

  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)
    paint() // not before: super.onCreate sets the background of the theme, petrol
    turnIfLarge()
    // A phone that goes to sleep pauses the analysis.
    window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
    ViewCompat.setOnApplyWindowInsetsListener(findViewById(android.R.id.content)) { view, insets ->
      val covered = insets.getInsets(
        WindowInsetsCompat.Type.systemBars() or
          WindowInsetsCompat.Type.displayCutout() or
          WindowInsetsCompat.Type.ime()
      )
      // Android 15 ignores the colour of the status bar: this strip shows behind it.
      view.background = LayerDrawable(arrayOf(ColorDrawable(getColor(R.color.petrol)))).apply {
        setLayerGravity(0, Gravity.TOP or Gravity.FILL_HORIZONTAL)
        setLayerHeight(0, covered.top)
      }
      view.setPadding(covered.left, covered.top, covered.right, covered.bottom)
      WindowInsetsCompat.CONSUMED // or the WebView makes room for them a second time
    }
  }

  override fun onWebViewCreate(webView: WebView) {
    this.webView = webView
    webView.settings.textZoom = 100 // the page grows as a whole, by fontScale()
    webView.settings.useWideViewPort = true // or the page's viewport tag does not count
    webView.addJavascriptInterface(Bridge(), "android")
    paint()
  }

  override fun onConfigurationChanged(newConfig: Configuration) {
    super.onConfigurationChanged(newConfig)
    turnIfLarge()
    paint()
  }

  /** Upright on a phone; a tablet or an open foldable (600 dp or more on its short side) turns. */
  private fun turnIfLarge() {
    requestedOrientation =
      if (resources.configuration.smallestScreenWidthDp < 600) ActivityInfo.SCREEN_ORIENTATION_PORTRAIT
      else ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
  }

  /** The colour of the page behind the WebView and the navigation bar, and icons that can be read on it. */
  private fun paint() {
    val dark = isDark
    val page = getColor(if (dark) R.color.page_dark else R.color.page_light)
    // Before Android 8 the icons at the bottom are always light: there the bar itself is petrol.
    enableEdgeToEdge(
      SystemBarStyle.dark(Color.TRANSPARENT),
      if (dark) SystemBarStyle.dark(Color.TRANSPARENT)
      else SystemBarStyle.light(Color.TRANSPARENT, getColor(R.color.petrol))
    )
    window.setBackgroundDrawable(ColorDrawable(page))
    webView?.setBackgroundColor(page)
  }

  /** `window.android` in the pages. Its methods run on a thread of the WebView. */
  private inner class Bridge {
    @JavascriptInterface
    fun setTheme(theme: String?) = runOnUiThread {
      choices.edit { putString("theme", theme) }
      paint()
    }

    @JavascriptInterface
    fun fontScale(): Float = resources.configuration.fontScale

    /** The back button on the list: like Home. Quitting takes two seconds, and an app opened again meanwhile dies too. */
    @JavascriptInterface
    fun leave() = runOnUiThread { moveTaskToBack(true) }

    /** "Android 16, Google Pixel 7a" */
    @JavascriptInterface
    fun system(): String = "Android ${Build.VERSION.RELEASE}, ${Build.MANUFACTURER} ${Build.MODEL}"

    /** Why the app closed last time. "": nothing wrong, or already told. null: before Android 11 the system does not say. */
    @JavascriptInterface
    fun lastExit(): String? {
      if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) return null
      val exits = getSystemService(ActivityManager::class.java).getHistoricalProcessExitReasons(null, 0, 0)
      val last = exits.firstOrNull { it.processName == packageName } // not the processes of the WebView
      val seen = choices.getLong(LAST_EXIT, -1L) // -1: the first time, and what happened before is not of this version
      choices.edit { putLong(LAST_EXIT, maxOf(seen, last?.timestamp ?: 0L)) }
      if (last == null || seen < 0 || last.timestamp <= seen) return ""
      val reason = when (last.reason) {
        ApplicationExitInfo.REASON_CRASH -> "crash"
        ApplicationExitInfo.REASON_CRASH_NATIVE -> "native crash"
        ApplicationExitInfo.REASON_ANR -> "not responding"
        ApplicationExitInfo.REASON_EXIT_SELF -> if (last.status == 0) return "" else "exit ${last.status}" // Stockfish that gives up
        else -> return "" // the person closed it, or the system needed the memory
      }
      return listOfNotNull(reason, last.description).joinToString(": ")
    }
  }
}
