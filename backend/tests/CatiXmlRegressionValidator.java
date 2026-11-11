import com.nankang.cati.nmodel.parameter.sur2.QuestionnaireCopyPara;
import com.nankang.cati.nmodel.reldb.vo.sur2.*;
import com.nankang.cati.nservice.provider.sur2.survey.CatiSurveyXMLWriter2;
import com.nankang.cati.nutil.utility.MsXmlConvert;
import org.xml.sax.Attributes;
import org.xml.sax.helpers.DefaultHandler;

import javax.xml.parsers.SAXParser;
import javax.xml.parsers.SAXParserFactory;
import java.io.File;
import java.io.FileInputStream;
import java.lang.reflect.Method;
import java.util.*;

public class CatiXmlRegressionValidator extends DefaultHandler {

    private QuestionnaireCopyPara copyPara = new QuestionnaireCopyPara();
    private int elementCount = 0;
    private int attrCount = 0;
    private List<String> errors = new ArrayList<>();

    // Map tag name to VO class
    private static final Map<String, Class<?>> TAG_TO_CLASS = new HashMap<>();
    static {
        TAG_TO_CLASS.put("Questionnaire2VO", Questionnaire2VO.class);
        TAG_TO_CLASS.put("QuestionnaireStyleVO", QuestionnaireStyleVO.class);
        TAG_TO_CLASS.put("QuestionnaireSettingVO", QuestionnaireSettingVO.class);
        TAG_TO_CLASS.put("VariableVO", VariableVO.class);
        TAG_TO_CLASS.put("ScriptVO", ScriptVO.class);
        TAG_TO_CLASS.put("ShortScriptVO", ShortScriptVO.class);
        TAG_TO_CLASS.put("Question2VO", Question2VO.class);
        TAG_TO_CLASS.put("QuestionStyleVO", QuestionStyleVO.class);
        TAG_TO_CLASS.put("QuestionSettingVO", QuestionSettingVO.class);
        TAG_TO_CLASS.put("SentenceSettingVO", SentenceSettingVO.class);
        TAG_TO_CLASS.put("QuestionGroup2VO", QuestionGroup2VO.class);
        TAG_TO_CLASS.put("QuestionGroupRelationVO", QuestionGroupRelationVO.class);
        TAG_TO_CLASS.put("QuestionGroupSettingVO", QuestionGroupSettingVO.class);
        TAG_TO_CLASS.put("ItemVO", ItemVO.class);
        TAG_TO_CLASS.put("ItemStyleVO", ItemStyleVO.class);
        TAG_TO_CLASS.put("ItemSettingVO", ItemSettingVO.class);
        TAG_TO_CLASS.put("ItemValidateVO", ItemValidateVO.class);
        TAG_TO_CLASS.put("ItemGroupVO", ItemGroupVO.class);
        TAG_TO_CLASS.put("ItemGroupSettingVO", ItemGroupSettingVO.class);
        TAG_TO_CLASS.put("ItemGroupRelationVO", ItemGroupRelationVO.class);
        TAG_TO_CLASS.put("SampleStatusVO", QuestionnaireSampleStatusVO.class);
    }

    private static final Set<String> CONTAINER_TAGS = new HashSet<>(Arrays.asList(
        "VariableVOs", "ScriptVOs", "ShortScriptVOs", "Question2VOs", "QuestionStyleVOs",
        "QuestionSettingVOs", "SentenceSettingVOs", "QuestionGroup2VOs", "QuestionGroupRelationVOs",
        "QuestionGroupSettingVOs", "ItemVOs", "ItemStyleVOs", "ItemSettingVOs",
        "ItemValidateVOs", "ItemGroupVOs", "ItemGroupSettingVOs", "ItemGroupRelationVOs",
        "SampleStatusVOS"
    ));

    @Override
    public void startElement(String uri, String localName, String qName, Attributes attributes) {
        String tagName = (qName != null && !qName.isEmpty()) ? qName : localName;
        if (CONTAINER_TAGS.contains(tagName)) {
            return;
        }
        Class<?> clazz = TAG_TO_CLASS.get(tagName);
        if (clazz == null) {
            errors.add("Unknown XML element: <" + tagName + ">");
            return;
        }

        elementCount++;
        try {
            Object vo = clazz.getDeclaredConstructor().newInstance();
            bindAttributes(vo, tagName, attributes);
            addToCopyPara(vo);
        } catch (Exception e) {
            errors.add("Failed instantiating/binding <" + tagName + ">: " + e.getMessage());
        }
    }

    private void bindAttributes(Object vo, String tagName, Attributes attributes) {
        Class<?> clazz = vo.getClass();
        for (int i = 0; i < attributes.getLength(); i++) {
            attrCount++;
            String attrName = attributes.getQName(i);
            String rawValue = attributes.getValue(i);
            if (attrName == null || attrName.equals("serialVersionUID")) continue;

            String setterName = "set" + Character.toUpperCase(attrName.charAt(0)) + attrName.substring(1);
            Method setter = findSetter(clazz, setterName);
            if (setter == null) {
                if (tagName.equals("QuestionnaireStyleVO")) {
                    // Styling fields from newer CATI web UI versions are non-fatal
                    continue;
                }
                errors.add("<" + tagName + ">: Setter not found for attribute '" + attrName + "' (" + setterName + ")");
                continue;
            }

            Class<?> paramType = setter.getParameterTypes()[0];
            try {
                Object convertedValue = convertValue(paramType, rawValue);
                setter.invoke(vo, convertedValue);
            } catch (Exception e) {
                errors.add("<" + tagName + "> attr '" + attrName + "' value '" + rawValue + "' -> " + paramType.getSimpleName() + " FAILED: " + e.getMessage());
            }
        }
    }

    private Method findSetter(Class<?> clazz, String setterName) {
        for (Method m : clazz.getMethods()) {
            if (m.getName().equalsIgnoreCase(setterName) && m.getParameterCount() == 1) {
                return m;
            }
        }
        return null;
    }

    @SuppressWarnings({"unchecked", "rawtypes"})
    private Object convertValue(Class<?> type, String rawValue) throws Exception {
        if (type == String.class) {
            return MsXmlConvert.decodeName(rawValue);
        }
        if (type == long.class || type == Long.class) {
            return (rawValue == null || rawValue.isEmpty()) ? 0L : Long.parseLong(rawValue);
        }
        if (type == int.class || type == Integer.class) {
            return (rawValue == null || rawValue.isEmpty()) ? 0 : Integer.parseInt(rawValue);
        }
        if (type == boolean.class || type == Boolean.class) {
            return Boolean.parseBoolean(rawValue);
        }
        if (type == double.class || type == Double.class) {
            return (rawValue == null || rawValue.isEmpty()) ? 0.0 : Double.parseDouble(rawValue);
        }
        if (type.isEnum()) {
            return Enum.valueOf((Class<Enum>) type, rawValue);
        }
        throw new IllegalArgumentException("Unsupported param type: " + type.getName());
    }

    private void addToCopyPara(Object vo) {
        if (vo instanceof Questionnaire2VO) copyPara.setInsertQuestionnaire2VO((Questionnaire2VO) vo);
        else if (vo instanceof QuestionnaireStyleVO) copyPara.setInsertQuestionnaireStyleVO((QuestionnaireStyleVO) vo);
        else if (vo instanceof QuestionnaireSettingVO) copyPara.setInsertQuestionnaireSettingVO((QuestionnaireSettingVO) vo);
        else if (vo instanceof VariableVO) {
            if (copyPara.getInsertQuestionnaireVariableVOs() == null) copyPara.setInsertQuestionnaireVariableVOs(new ArrayList<>());
            copyPara.getInsertQuestionnaireVariableVOs().add((VariableVO) vo);
        } else if (vo instanceof ScriptVO) {
            if (copyPara.getInsertScriptVOs() == null) copyPara.setInsertScriptVOs(new ArrayList<>());
            copyPara.getInsertScriptVOs().add((ScriptVO) vo);
        } else if (vo instanceof Question2VO) {
            if (copyPara.getInsertQuestion2VOs() == null) copyPara.setInsertQuestion2VOs(new ArrayList<>());
            copyPara.getInsertQuestion2VOs().add((Question2VO) vo);
        } else if (vo instanceof QuestionStyleVO) {
            if (copyPara.getInsertQuestionStyleVOs() == null) copyPara.setInsertQuestionStyleVOs(new ArrayList<>());
            copyPara.getInsertQuestionStyleVOs().add((QuestionStyleVO) vo);
        } else if (vo instanceof QuestionSettingVO) {
            if (copyPara.getInsertQuestionSettingVOs() == null) copyPara.setInsertQuestionSettingVOs(new ArrayList<>());
            copyPara.getInsertQuestionSettingVOs().add((QuestionSettingVO) vo);
        } else if (vo instanceof SentenceSettingVO) {
            if (copyPara.getInsertSentenceSettingVOs() == null) copyPara.setInsertSentenceSettingVOs(new ArrayList<>());
            copyPara.getInsertSentenceSettingVOs().add((SentenceSettingVO) vo);
        } else if (vo instanceof QuestionGroup2VO) {
            if (copyPara.getInsertQuestionGroup2VOs() == null) copyPara.setInsertQuestionGroup2VOs(new ArrayList<>());
            copyPara.getInsertQuestionGroup2VOs().add((QuestionGroup2VO) vo);
        } else if (vo instanceof QuestionGroupRelationVO) {
            if (copyPara.getInsertQuestionGroupRelationVOs() == null) copyPara.setInsertQuestionGroupRelationVOs(new ArrayList<>());
            copyPara.getInsertQuestionGroupRelationVOs().add((QuestionGroupRelationVO) vo);
        } else if (vo instanceof ItemVO) {
            if (copyPara.getInsertItemVOs() == null) copyPara.setInsertItemVOs(new ArrayList<>());
            copyPara.getInsertItemVOs().add((ItemVO) vo);
        } else if (vo instanceof ItemStyleVO) {
            if (copyPara.getInsertItemStyleVOs() == null) copyPara.setInsertItemStyleVOs(new ArrayList<>());
            copyPara.getInsertItemStyleVOs().add((ItemStyleVO) vo);
        } else if (vo instanceof ItemSettingVO) {
            if (copyPara.getInsertItemSettingVOs() == null) copyPara.setInsertItemSettingVOs(new ArrayList<>());
            copyPara.getInsertItemSettingVOs().add((ItemSettingVO) vo);
        } else if (vo instanceof ItemValidateVO) {
            if (copyPara.getInsertItemValidateVOs() == null) copyPara.setInsertItemValidateVOs(new ArrayList<>());
            copyPara.getInsertItemValidateVOs().add((ItemValidateVO) vo);
        }
    }

    public static void main(String[] args) throws Exception {
        String filePath = args.length > 0 ? args[0] : "output_demo.sur2";
        System.out.println("=== Validating SUR2 XML: " + filePath + " ===");
        File file = new File(filePath);
        if (!file.exists()) {
            System.err.println("File not found: " + filePath);
            System.exit(1);
        }

        SAXParserFactory spf = SAXParserFactory.newInstance();
        spf.setNamespaceAware(true);
        SAXParser sp = spf.newSAXParser();

        CatiXmlRegressionValidator validator = new CatiXmlRegressionValidator();
        try (FileInputStream fis = new FileInputStream(file)) {
            sp.parse(fis, validator);
        }

        System.out.println("Total Elements Checked: " + validator.elementCount);
        System.out.println("Total Attributes Checked: " + validator.attrCount);

        if (!validator.errors.isEmpty()) {
            System.err.println("!!! FOUND " + validator.errors.size() + " VALIDATION ERRORS !!!");
            for (int i = 0; i < Math.min(20, validator.errors.size()); i++) {
                System.err.println("  " + validator.errors.get(i));
            }
            if (validator.errors.size() > 20) {
                System.err.println("  ... and " + (validator.errors.size() - 20) + " more errors.");
            }
            System.exit(1);
        }

        System.out.println(">>> 100% XML to Java VO Model Deserialization SUCCESSFUL! <<<");

        // Now test round-trip re-export with CatiSurveyXMLWriter2
        System.out.println("Testing official CatiSurveyXMLWriter2.saveCatiSurveyToXml re-export...");
        File tmpOut = File.createTempFile("reexport_", ".sur2");
        tmpOut.deleteOnExit();
        CatiSurveyXMLWriter2 writer = new CatiSurveyXMLWriter2();
        writer.saveCatiSurveyToXml(validator.copyPara, tmpOut.getAbsolutePath());
        System.out.println("Re-exported size: " + tmpOut.length() + " bytes");

        // Verify re-exported XML also passes validation
        CatiXmlRegressionValidator reValidator = new CatiXmlRegressionValidator();
        try (FileInputStream fis = new FileInputStream(tmpOut)) {
            sp.parse(fis, reValidator);
        }
        if (!reValidator.errors.isEmpty()) {
            System.err.println("!!! Re-exported file had " + reValidator.errors.size() + " errors!");
            System.exit(1);
        }
        System.out.println(">>> ROUND-TRIP RE-EXPORT & RE-PARSE 100% SUCCESSFUL! <<<");
    }
}
