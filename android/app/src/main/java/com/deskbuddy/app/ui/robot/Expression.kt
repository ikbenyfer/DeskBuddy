package com.deskbuddy.app.ui.robot

/**
 * Doelwaarden voor het gezicht. Alles wordt vloeiend geanimeerd tussen uitdrukkingen.
 *  eyeOpen     0 = dicht, 1 = open
 *  eyeW/eyeH   grootte-factor
 *  lidAngle    schuine bovenste oogleden (+ = boos/vastberaden, - = verdrietig)
 *  smileLids   onderste oogleden die omhoog duwen (blije ^^-ogen)
 *  mouthCurve  -1 = droevig, 0 = recht, 1 = grote glimlach
 *  mouthOpen   0..1
 *  mouthW      breedte-factor
 *  leftScale / rightScale  asymmetrie (knipoog, verward)
 *  pupilX/Y    vaste kijkrichting (-1..1), wordt gecombineerd met rondkijken
 *  hue         0 = cyaan, 1 = blauw (luisteren), 2 = roze (liefde), 3 = rood (fout), 4 = grijs (offline), 5 = groen (gelukt)
 */
data class FaceTarget(
    val eyeOpen: Float = 1f,
    val eyeW: Float = 1f,
    val eyeH: Float = 1f,
    val lidAngle: Float = 0f,
    val smileLids: Float = 0f,
    val mouthCurve: Float = 0.35f,
    val mouthOpen: Float = 0f,
    val mouthW: Float = 1f,
    val leftScale: Float = 1f,
    val rightScale: Float = 1f,
    val pupilX: Float = 0f,
    val pupilY: Float = 0f,
    val pupilSize: Float = 1f,
    val hue: Int = 0,
    val wander: Boolean = true,
)

enum class Extra { NONE, ZZZ, HEARTS, QUESTION, EXCLAIM, SWEAT, SPARKLES, THINK_DOTS, WAVES, TEAR, SPIRAL, GEAR }

enum class Expression(val label: String, val target: FaceTarget, val extra: Extra = Extra.NONE) {
    IDLE("Rustig", FaceTarget()),
    LISTENING("Luistert", FaceTarget(eyeH = 1.12f, eyeW = 1.05f, mouthCurve = 0.15f, mouthW = 0.7f, hue = 1, pupilSize = 1.1f), Extra.WAVES),
    THINKING("Denkt na", FaceTarget(eyeH = 0.85f, lidAngle = 0.1f, mouthCurve = 0f, mouthW = 0.55f, pupilY = -0.7f, wander = false), Extra.THINK_DOTS),
    WORKING("Bezig", FaceTarget(eyeH = 0.75f, lidAngle = 0.35f, mouthCurve = 0.1f, mouthW = 0.6f, pupilY = 0.2f), Extra.GEAR),
    HAPPY("Blij", FaceTarget(smileLids = 0.55f, mouthCurve = 0.9f, mouthOpen = 0.15f, mouthW = 1.15f, hue = 5)),
    EXCITED("Enthousiast", FaceTarget(eyeH = 1.2f, eyeW = 1.1f, smileLids = 0.3f, mouthCurve = 1f, mouthOpen = 0.45f, mouthW = 1.2f, pupilSize = 1.25f), Extra.SPARKLES),
    SURPRISED("Verbaasd", FaceTarget(eyeH = 1.3f, eyeW = 1.15f, mouthCurve = 0f, mouthOpen = 0.75f, mouthW = 0.45f, pupilSize = 0.7f, wander = false), Extra.EXCLAIM),
    CONFUSED("Verward", FaceTarget(lidAngle = -0.15f, mouthCurve = -0.2f, mouthW = 0.7f, leftScale = 1.15f, rightScale = 0.8f, pupilX = 0.4f, wander = false), Extra.QUESTION),
    CURIOUS("Nieuwsgierig", FaceTarget(eyeH = 1.08f, leftScale = 0.92f, rightScale = 1.12f, mouthCurve = 0.3f, mouthW = 0.6f, pupilX = -0.3f, pupilY = -0.2f), Extra.QUESTION),
    SAD("Verdrietig", FaceTarget(eyeH = 0.85f, lidAngle = -0.45f, mouthCurve = -0.8f, mouthW = 0.8f, pupilY = 0.5f, hue = 4, wander = false), Extra.TEAR),
    OFFLINE("Pc offline", FaceTarget(eyeH = 0.7f, lidAngle = -0.35f, mouthCurve = -0.55f, mouthW = 0.7f, pupilY = 0.6f, hue = 4, wander = false), Extra.NONE),
    SLEEPING("Slaapt", FaceTarget(eyeOpen = 0f, mouthCurve = 0.1f, mouthW = 0.45f, mouthOpen = 0.1f, wander = false), Extra.ZZZ),
    SLEEPY("Slaperig", FaceTarget(eyeOpen = 0.35f, mouthCurve = 0.05f, mouthOpen = 0.25f, mouthW = 0.5f, pupilY = 0.4f, wander = false)),
    LOVE("Liefde", FaceTarget(smileLids = 0.2f, mouthCurve = 1f, mouthOpen = 0.2f, hue = 2), Extra.HEARTS),
    WINK("Knipoog", FaceTarget(smileLids = 0.3f, mouthCurve = 0.8f, mouthW = 1.05f, rightScale = 0.08f)),
    PROUD("Trots", FaceTarget(smileLids = 0.4f, lidAngle = 0.15f, mouthCurve = 0.75f, mouthW = 1.1f, pupilY = -0.3f), Extra.SPARKLES),
    DIZZY("Fout", FaceTarget(mouthCurve = -0.3f, mouthOpen = 0.35f, mouthW = 0.6f, hue = 3, wander = false), Extra.SPIRAL),
    SCARED("Geschrokken", FaceTarget(eyeH = 1.25f, eyeW = 0.9f, lidAngle = -0.25f, mouthCurve = -0.5f, mouthOpen = 0.3f, mouthW = 0.8f, pupilSize = 0.6f), Extra.SWEAT),
    BORED("Verveeld", FaceTarget(eyeOpen = 0.55f, lidAngle = 0f, mouthCurve = -0.05f, mouthW = 0.55f, pupilX = 0.8f, wander = false)),
    ;

    companion object {
        fun fromMood(mood: String?): Expression = when (mood?.lowercase()) {
            "happy" -> HAPPY
            "excited" -> EXCITED
            "thinking" -> THINKING
            "curious" -> CURIOUS
            "surprised" -> SURPRISED
            "confused" -> CONFUSED
            "sad" -> SAD
            "love" -> LOVE
            "wink" -> WINK
            "proud" -> PROUD
            "sleepy" -> SLEEPY
            "scared" -> SCARED
            "error", "dizzy" -> DIZZY
            else -> HAPPY
        }
    }
}
